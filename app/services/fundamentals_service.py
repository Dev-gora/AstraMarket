"""Fundamentals service: fetch, cache and shape company financial statements and ratios.

Source: Yahoo Finance fundamentals-timeseries (public, unofficial). Values are reported history.
Missing items are reported as missing; nothing is estimated.
"""

from __future__ import annotations

import json
import time
from datetime import date, timedelta
from typing import Any, Callable

from ..adapters.data import fundamentals as fb_adapter
from ..adapters.data.http_client import GuardedHttpClient
from ..core import fundamentals as fb_core
from ..core.models import iso, utcnow
from . import scan_service

SOURCE = fb_adapter.SOURCE_YAHOO_FUNDAMENTALS


def _default_client() -> GuardedHttpClient:
    return GuardedHttpClient(timeout=25.0, max_retries=2)


def refresh_fundamentals(db: Any, instrument_id: str, *, client: GuardedHttpClient | None = None, now: Any = None) -> dict[str, Any]:
    """Fetch and store fundamentals for one stock instrument."""
    row = scan_service.load_instruments(db)
    inst = next((i for i in row if i.id == instrument_id), None)
    if inst is None:
        return {"status": "NOT_FOUND", "error": "Instrument was not found."}
    meta = inst.metadata or {}
    ysym = meta.get("yahoo_symbol")
    if not ysym or meta.get("asset_class") != "STOCK" or inst.market != "IN_STOCK":
        return {"status": "NOT_SUPPORTED", "error": "Fundamentals are loaded for Indian stocks only."}
    now = now or utcnow()
    p1 = int((now - timedelta(days=365 * 10)).timestamp())
    p2 = int(now.timestamp()) + 86400
    own = client is None
    client = client or _default_client()
    try:
        resp = client.get(fb_adapter.timeseries_url(ysym, p1, p2))
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ValueError("The fundamentals source returned a non-JSON reply.") from exc
        parsed = fb_adapter.parse_timeseries(payload)
    finally:
        if own:
            client.close()
    fetched_at = iso(now)
    coverage = {
        "available_types": parsed["available_types"],
        "missing_types": parsed["missing_types"],
        "known_unavailable": parsed["known_unavailable"],
    }
    db.execute(
        """
        INSERT INTO fundamentals (instrument_id, source, fetched_at, currency, annual_json, quarterly_json, trailing_json, coverage_json)
        VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(instrument_id) DO UPDATE SET source=excluded.source, fetched_at=excluded.fetched_at, currency=excluded.currency,
            annual_json=excluded.annual_json, quarterly_json=excluded.quarterly_json, trailing_json=excluded.trailing_json, coverage_json=excluded.coverage_json
        """,
        (instrument_id, SOURCE, fetched_at, parsed.get("currency"), json.dumps(parsed["annual"]), json.dumps(parsed["quarterly"]), json.dumps(parsed["trailing"]), json.dumps(coverage)),
    )
    return {
        "status": "DONE",
        "instrument_id": instrument_id,
        "symbol": inst.symbol,
        "fetched_at": fetched_at,
        "annual_periods": len(parsed["annual"]),
        "quarterly_periods": len(parsed["quarterly"]),
        "missing_types": parsed["missing_types"],
    }


def load_fundamentals(db: Any, instrument_id: str) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM fundamentals WHERE instrument_id=?", (instrument_id,))
    if not row:
        return None
    return {
        "source": row["source"],
        "fetched_at": row["fetched_at"],
        "currency": row.get("currency"),
        "annual": json.loads(row["annual_json"] or "[]"),
        "quarterly": json.loads(row["quarterly_json"] or "[]"),
        "trailing": json.loads(row["trailing_json"] or "{}"),
        "coverage": json.loads(row["coverage_json"] or "{}"),
    }


def _dividends_ttm(db: Any, instrument_id: str, as_of_day: str | None) -> float | None:
    if not as_of_day:
        return None
    rows = db.query("SELECT value, ex_date FROM corporate_actions WHERE instrument_id=? AND action_type='DIVIDEND' ORDER BY ex_date DESC LIMIT 60", (instrument_id,))
    total = 0.0
    found = False
    try:
        end = date.fromisoformat(as_of_day[:10])
        start = (end - timedelta(days=365)).isoformat()
        end_s = end.isoformat()
    except ValueError:
        return None
    for r in rows:
        ex = str(r.get("ex_date") or "")[:10]
        if start <= ex <= end_s:
            try:
                total += float(r["value"])
                found = True
            except (TypeError, ValueError):
                continue
    return round(total, 4) if found else 0.0


def summary(db: Any, instrument_id: str, *, price: float | None, as_of_day: str | None) -> dict[str, Any]:
    """Fundamentals block for an asset page. Never invents values."""
    stored = load_fundamentals(db, instrument_id)
    div_ttm = _dividends_ttm(db, instrument_id, as_of_day) if price is not None else None
    if not stored:
        return {
            "available": False,
            "status": "NOT_LOADED",
            "source": SOURCE,
            "note": "Financial statements are not loaded for this stock yet. Press 'Load fundamentals' on this page or run scripts/refresh_research_data.py --fundamentals. The app does not show estimated values.",
            "ratios": {},
            "annual": [],
            "quarterly": [],
            "missing": fb_core.derive(None, price=price)["missing"],
            "dividends_ttm": div_ttm,
            "shareholding": {"available": False, "note": "Shareholding pattern data is not available from the connected free sources."},
        }
    derived = fb_core.derive(stored, price=price, dividends_ttm=div_ttm)
    coverage = stored.get("coverage") or {}
    return {
        "available": derived["available"],
        "status": "LOADED" if derived["available"] else "EMPTY",
        "source": stored["source"],
        "fetched_at": stored["fetched_at"],
        "currency": stored.get("currency") or "INR",
        "latest_period": derived.get("latest_period"),
        "periods": derived.get("periods") or [],
        "ratios": derived["ratios"],
        "flags": derived["flags"],
        "annual": stored.get("annual") or [],
        "quarterly": stored.get("quarterly") or [],
        "trailing": stored.get("trailing") or {},
        "missing": derived["missing"],
        "known_unavailable": coverage.get("known_unavailable") or list(fb_adapter.KNOWN_UNAVAILABLE),
        "method_note": derived["note"],
        "dividends_ttm": div_ttm,
        "shareholding": {"available": False, "note": "Shareholding pattern data (promoter, FII, DII, public) is not available from the connected free sources. No values are estimated."},
    }


def refresh_all(
    db: Any,
    *,
    limit: int | None = None,
    force: bool = False,
    sleep_seconds: float = 0.15,
    client: GuardedHttpClient | None = None,
    progress: Callable[[dict[str, Any]], None] | None = None,
    now: Any = None,
) -> dict[str, Any]:
    """Load fundamentals for stored Indian stocks. Existing rows are skipped unless force=True."""
    rows = db.query("SELECT id, symbol, metadata_json FROM instruments ORDER BY symbol")
    targets: list[dict[str, Any]] = []
    for r in rows:
        meta = json.loads(r.get("metadata_json") or "{}")
        if meta.get("asset_class") != "STOCK" or not meta.get("yahoo_symbol") or meta.get("demo"):
            continue
        targets.append(r)
    have = {r["instrument_id"] for r in db.query("SELECT instrument_id FROM fundamentals")}
    if not force:
        targets = [t for t in targets if t["id"] not in have]
    if limit is not None:
        targets = targets[: max(0, limit)]
    own = client is None
    client = client or _default_client()
    done = 0
    errors: list[dict[str, str]] = []
    skipped = 0
    try:
        for t in targets:
            try:
                res = refresh_fundamentals(db, t["id"], client=client, now=now)
                if res.get("status") == "DONE":
                    done += 1
                else:
                    skipped += 1
            except Exception as exc:
                errors.append({"symbol": t["symbol"], "error": str(exc)[:200]})
            if progress is not None:
                progress({"done": done + len(errors), "total": len(targets), "last": t["symbol"], "errors": len(errors)})
            if sleep_seconds:
                time.sleep(sleep_seconds)
    finally:
        if own:
            client.close()
    return {
        "status": "DONE" if not errors else ("PARTIAL" if done else "FAILED"),
        "targets": len(targets),
        "loaded": done,
        "skipped": skipped,
        "errors": errors[:50],
        "error_count": len(errors),
        "note": "Fundamentals come from Yahoo Finance reported statements. Revenue, quarterly EPS and shareholding pattern are not available from this endpoint.",
    }
