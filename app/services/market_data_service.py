"""Real market data ingestion: NSE NIFTY 50 list, Yahoo daily history, ETFs, crypto.

- Source of history: Yahoo Finance public chart endpoint (unofficial, free, no key).
- Constituent list: NSE ind_nifty50list.csv (current constituents only -> survivorship bias).
- Crypto history is also from Yahoo (BTC-USD / ETH-USD), tagged source YAHOO. Trades are
  simulated on paper accounts at CoinDCX venue rules.
- Existing rows are never overwritten; updates only append new bars.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import timedelta
from typing import Any, Callable

from ..adapters.data import nse, yahoo
from ..adapters.data.http_client import GuardedHttpClient, SourceHttpError
from ..core.models import Instrument, iso, parse_iso, utcnow
from ..core.money import D
from . import scan_service

NIFTY50_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
TOTAL_MARKET_URL = "https://nsearchives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv"
# Extra NSE indices tracked with real daily bars. NIFTY 50 is added by index_instrument().
INDEXES = [
    ("NIFTYBANK", "^NSEBANK", "NIFTY BANK"),
    ("NIFTYIT", "^CNXIT", "NIFTY IT"),
    ("NIFTYNEXT50", "^NSMIDCP", "NIFTY NEXT 50"),
    ("NIFTY500", "^CRSLDX", "NIFTY 500"),
    ("NIFTYMIDCAP50", "^NSEMDCP50", "NIFTY MIDCAP 50"),
]
NSE_HEADERS = {"Accept": "*/*", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"}
YAHOO_SOURCE = yahoo.SOURCE_YAHOO

ETFS = [
    ("NIFTYBEES", "Nippon India ETF Nifty 50 BeES"),
    ("GOLDBEES", "Nippon India ETF Gold BeES"),
    ("JUNIORBEES", "Nippon India ETF Nifty Next 50 Junior BeES"),
]
CRYPTO = [
    ("BTC", "BTC-USD", "Bitcoin"),
    ("ETH", "ETH-USD", "Ethereum"),
    ("SOL", "SOL-USD", "Solana"),
    ("XRP", "XRP-USD", "XRP"),
    ("BNB", "BNB-USD", "BNB"),
    ("DOGE", "DOGE-USD", "Dogecoin"),
    ("ADA", "ADA-USD", "Cardano"),
]


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def index_instrument(symbol: str = "NIFTY50", yahoo_symbol: str = "^NSEI", name: str = "NIFTY 50") -> Instrument:
    return Instrument(
        id="ins_nse_NIFTY50" if symbol == "NIFTY50" else f"ins_nse_index_{symbol}",
        market="IN_INDEX",
        exchange="NSE",
        symbol=symbol,
        name=name,
        currency="INR",
        sector="Index",
        tick_size=D("0.05"),
        qty_step=D("1"),
        min_qty=D("1"),
        metadata={"asset_class": "INDEX", "yahoo_symbol": yahoo_symbol, "source": YAHOO_SOURCE},
    )


def stock_instrument(row: dict[str, str]) -> Instrument:
    symbol = row["symbol"]
    safe = symbol.replace("&", "AND").replace("-", "_")
    return Instrument(
        id=f"ins_nse_{safe}",
        market="IN_STOCK",
        exchange="NSE",
        symbol=symbol,
        name=row["name"],
        currency="INR",
        sector=row.get("industry") or None,
        tick_size=D("0.05"),
        qty_step=D("1"),
        min_qty=D("1"),
        metadata={"asset_class": "STOCK", "yahoo_symbol": f"{symbol}.NS", "isin": row.get("isin") or None, "source": YAHOO_SOURCE},
    )


def etf_instrument(symbol: str, name: str) -> Instrument:
    return Instrument(
        id=f"ins_nse_etf_{symbol}",
        market="IN_STOCK",
        exchange="NSE",
        symbol=symbol,
        name=name,
        currency="INR",
        sector="ETF",
        tick_size=D("0.05"),
        qty_step=D("1"),
        min_qty=D("1"),
        metadata={"asset_class": "ETF", "yahoo_symbol": f"{symbol}.NS", "source": YAHOO_SOURCE},
    )


def crypto_instrument(base: str, yahoo_symbol: str, name: str) -> Instrument:
    return Instrument(
        id=f"ins_coindcx_{base.lower()}_usdt",
        market="CRYPTO",
        exchange="COINDCX",
        symbol=f"{base}_USDT",
        name=name,
        currency="USDT",
        timezone="UTC",
        sector="Crypto",
        tick_size=D("0.01"),
        qty_step=D("0.0001"),
        min_qty=D("0.0001"),
        min_value=D("1"),
        metadata={
            "asset_class": "CRYPTO",
            "base_asset": base,
            "quote_asset": "USDT",
            "yahoo_symbol": yahoo_symbol,
            "venue": "COINDCX",
            "data_source": YAHOO_SOURCE,
        },
    )


def _set_health(db: Any, source: str, ok: bool, error: str | None = None) -> None:
    now = iso(utcnow())
    db.execute("INSERT OR IGNORE INTO source_health (source) VALUES (?)", (source,))
    if ok:
        db.execute(
            "UPDATE source_health SET status='OK', last_success_at=?, last_error=NULL, failure_count=0, updated_at=? WHERE source=?",
            (now, now, source),
        )
    else:
        db.execute(
            "UPDATE source_health SET status='DOWN', last_error_at=?, last_error=?, failure_count=failure_count+1, updated_at=? WHERE source=?",
            (now, (error or "unknown error")[:300], now, source),
        )


def _quality(candles: list[Any], is_crypto: bool, skipped: int) -> tuple[str, list[str]]:
    issues: list[str] = []
    if skipped:
        issues.append(f"{skipped} bars skipped because prices were missing or invalid.")
    gaps = 0
    max_days = 3 if is_crypto else 7
    for a, b in zip(candles, candles[1:]):
        if (b.open_time - a.open_time).days > max_days:
            gaps += 1
    if gaps:
        issues.append(f"{gaps} calendar gaps longer than {max_days} days (weekends and trading holidays are normal).")
    status = "WARN" if skipped else "OK"
    return status, issues


def _save_target(
    db: Any,
    client: GuardedHttpClient,
    inst: Instrument,
    ysym: str,
    years: float,
    now: Any,
) -> dict[str, Any]:
    scan_service.upsert_instrument(db, inst)
    is_crypto = inst.market == "CRYPTO"
    last = db.query_one(
        "SELECT MAX(open_time) AS t FROM candles WHERE instrument_id=? AND timeframe='1d' AND source=?",
        (inst.id, YAHOO_SOURCE),
    )
    if last and last.get("t"):
        p1 = int((parse_iso(last["t"]) - timedelta(days=5)).timestamp())
    else:
        p1 = int((now - timedelta(days=int(years * 365.25))).timestamp())
    p2 = int(now.timestamp()) + 86400
    resp = client.get(yahoo.chart_url(ysym), params=yahoo.chart_params(p1, p2))
    try:
        payload = resp.json()
    except ValueError as exc:
        raise SourceHttpError("BAD_JSON", "Yahoo returned a non-JSON reply") from exc
    parsed = yahoo.parse_chart(payload, ysym)
    candles = parsed["candles"]
    if not candles:
        raise SourceHttpError("NO_BARS", "Yahoo returned no daily bars")
    inserted = scan_service.save_candles(db, inst.id, candles)
    actions = 0
    with db.transaction() as conn:
        for div in parsed["dividends"]:
            cur = conn.execute(
                "INSERT OR IGNORE INTO corporate_actions (id, instrument_id, action_type, ex_date, value, details_json, source) VALUES (?,?,?,?,?,?,?)",
                (_id("ca"), inst.id, "DIVIDEND", div["ex_date"], div["amount"], json.dumps({"amount": div["amount"]}), YAHOO_SOURCE),
            )
            actions += cur.rowcount
        for sp in parsed["splits"]:
            cur = conn.execute(
                "INSERT OR IGNORE INTO corporate_actions (id, instrument_id, action_type, ex_date, value, details_json, source) VALUES (?,?,?,?,?,?,?)",
                (
                    _id("ca"),
                    inst.id,
                    "SPLIT",
                    sp["ex_date"],
                    sp["split_ratio"],
                    json.dumps({"numerator": sp["numerator"], "denominator": sp["denominator"], "ratio": sp["split_ratio"]}),
                    YAHOO_SOURCE,
                ),
            )
            actions += cur.rowcount
        status, issues = _quality(candles, is_crypto, parsed["skipped"])
        conn.execute(
            "INSERT INTO data_quality_reports (id, source, instrument_id, status, rows, first_date, last_date, issues_json) VALUES (?,?,?,?,?,?,?,?)",
            (
                _id("dq"),
                YAHOO_SOURCE,
                inst.id,
                status,
                len(candles),
                candles[0].open_time.strftime("%Y-%m-%d"),
                candles[-1].open_time.strftime("%Y-%m-%d"),
                json.dumps(issues),
            ),
        )
        conn.execute(
            "UPDATE instruments SET first_candle_at = COALESCE((SELECT MIN(open_time) FROM candles WHERE instrument_id=?), first_candle_at) WHERE id=?",
            (inst.id, inst.id),
        )
    return {
        "instrument_id": inst.id,
        "symbol": inst.symbol,
        "rows": len(candles),
        "inserted": inserted,
        "first_date": candles[0].open_time.strftime("%Y-%m-%d"),
        "last_date": candles[-1].open_time.strftime("%Y-%m-%d"),
        "adjusted": parsed["adjusted"],
        "corporate_actions_added": actions,
        "quality": status,
        "issues": issues,
    }


def update_market_data(
    db: Any,
    settings: dict[str, Any] | None = None,
    *,
    years: float = 10.0,
    include_stocks: bool = True,
    include_crypto: bool = True,
    include_etfs: bool = True,
    limit: int | None = None,
    client: GuardedHttpClient | None = None,
    sleep_seconds: float = 0.1,
    progress: Callable[[dict[str, Any]], None] | None = None,
    now: Any = None,
) -> dict[str, Any]:
    """Download and store daily history for NSE indices, the NSE stock universe, ETFs and crypto."""
    now = now or utcnow()
    own = client is None
    client = client or GuardedHttpClient(timeout=30.0, max_retries=2)
    errors: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    notes: list[str] = []
    targets: list[tuple[Instrument, str, str]] = []

    try:
        base_index = index_instrument()
        targets.append((base_index, "^NSEI", "INDEX"))
        for sym, ysym, nm in INDEXES:
            other = index_instrument(sym, ysym, nm)
            targets.append((other, ysym, "INDEX"))
        if include_stocks:
            rows = None
            list_error: str | None = None
            for list_url, list_name in ((TOTAL_MARKET_URL, "NIFTY Total Market"), (NIFTY50_URL, "NIFTY 50")):
                try:
                    resp = client.get(list_url, headers=NSE_HEADERS)
                    rows = nse.parse_nifty50_list(resp.text)
                    if rows:
                        _set_health(db, "NSE", True)
                        notes.append(f"Stock universe comes from the NSE {list_name} constituent list ({len(rows)} symbols). It lists current members only, so history has survivorship bias.")
                        break
                except Exception as exc:
                    list_error = str(exc)
                    continue
            if rows:
                for row in rows:
                    inst = stock_instrument(row)
                    targets.append((inst, inst.metadata["yahoo_symbol"], "STOCK"))
            else:  # keep going with stored instruments if any
                _set_health(db, "NSE", False, list_error or "list download failed")
                errors.append({"symbol": "NSE_STOCK_LIST", "error": list_error or "list download failed"})
                existing = scan_service.load_instruments(db)
                for inst in existing:
                    if inst.market == "IN_STOCK" and inst.metadata.get("asset_class") == "STOCK" and inst.metadata.get("yahoo_symbol"):
                        targets.append((inst, inst.metadata["yahoo_symbol"], "STOCK"))
                notes.append("The NSE list download failed. Stored stock instruments were updated instead.")
        if include_etfs:
            for sym, name in ETFS:
                inst = etf_instrument(sym, name)
                targets.append((inst, inst.metadata["yahoo_symbol"], "ETF"))
        if include_crypto:
            for base, ysym, name in CRYPTO:
                inst = crypto_instrument(base, ysym, name)
                targets.append((inst, ysym, "CRYPTO"))
        if limit is not None and limit > 0:
            targets = targets[:limit]

        try:
            for inst, ysym, kind in targets:
                try:
                    res = _save_target(db, client, inst, ysym, years, now)
                    res["kind"] = kind
                    results.append(res)
                    _set_health(db, YAHOO_SOURCE, True)
                except Exception as exc:
                    errors.append({"symbol": inst.symbol, "error": str(exc)})
                    _set_health(db, YAHOO_SOURCE, False, str(exc))
                if progress is not None:
                    progress({"done": len(results) + len(errors), "total": len(targets), "last": inst.symbol})
                if sleep_seconds:
                    time.sleep(sleep_seconds)
        finally:
            if own:
                client.close()
    except Exception as exc:  # pragma: no cover - defensive outer guard
        errors.append({"symbol": "UPDATE", "error": str(exc)})

    status = "DONE" if not errors else ("PARTIAL" if results else "FAILED")
    summary = {
        "status": status,
        "instruments": len(targets),
        "updated": len(results),
        "candles_inserted": sum(r["inserted"] for r in results),
        "corporate_actions_added": sum(r["corporate_actions_added"] for r in results),
        "errors": errors,
        "notes": notes,
        "results": results,
        "finished_at": iso(utcnow()),
    }
    db.execute(
        "INSERT INTO jobs (id, job_type, status, params_json, progress, result_json, started_at, finished_at) VALUES (?,?,?,?,?,?,?,?)",
        (
            _id("job"),
            "DATA_UPDATE",
            status,
            json.dumps({"years": years, "limit": limit, "include_crypto": include_crypto}),
            100,
            json.dumps({"updated": len(results), "errors": len(errors), "candles_inserted": summary["candles_inserted"]}),
            iso(now),
            iso(utcnow()),
        ),
    )
    return summary


def data_status(db: Any) -> dict[str, Any]:
    """Freshness and quality overview from stored rows."""
    instruments = db.query(
        "SELECT market, metadata_json, COUNT(*) AS n FROM instruments GROUP BY market, metadata_json"
    )
    counts = {"stocks": 0, "etfs": 0, "indices": 0, "crypto": 0}
    for row in instruments:
        meta = json.loads(row["metadata_json"] or "{}")
        if meta.get("demo"):
            continue
        cls = meta.get("asset_class")
        if cls == "STOCK":
            counts["stocks"] += row["n"]
        elif cls == "ETF":
            counts["etfs"] += row["n"]
        elif cls == "INDEX":
            counts["indices"] += row["n"]
        elif cls == "CRYPTO":
            counts["crypto"] += row["n"]
    quality = db.query(
        "SELECT q.*, i.symbol FROM data_quality_reports q LEFT JOIN instruments i ON i.id=q.instrument_id ORDER BY q.rowid DESC LIMIT 12"
    )
    for q in quality:
        q["issues"] = json.loads(q.pop("issues_json") or "[]")
    actions = db.query(
        "SELECT ca.action_type, COUNT(*) AS n FROM corporate_actions ca GROUP BY ca.action_type"
    )
    sources = db.query("SELECT source, status, last_success_at, last_error FROM source_health ORDER BY source")
    last = db.query_one("SELECT MAX(open_time) AS t FROM candles WHERE source=?", (YAHOO_SOURCE,))
    return {
        "universe": counts,
        "latest_bar": last["t"] if last else None,
        "quality_reports": quality,
        "corporate_actions": {a["action_type"]: a["n"] for a in actions},
        "sources": sources,
        "notes": [
            "History comes from Yahoo Finance public daily data (adjusted for splits and dividends when supplied).",
            "The NSE constituent list gives current members only. Past membership is not available, so universe history has survivorship bias.",
            "Crypto history uses Yahoo daily USD prices for 7 major coins. Paper crypto trades use CoinDCX style costs.",
        ],
    }


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
