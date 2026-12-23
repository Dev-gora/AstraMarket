"""Financial profile, existing holdings, watchlists, search, and portfolio intelligence."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

from ..core import portfolio as portfolio_core
from ..core.models import iso, utcnow
from ..core.money import D
from . import ai_service, scan_service


class ProfileError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def _dec(value: Any, name: str, *, allow_zero: bool = True) -> Decimal:
    try:
        d = D(str(value))
    except Exception as exc:
        raise ProfileError("BAD_NUMBER", f"{name} must be a number") from exc
    if d < 0 or (not allow_zero and d == 0):
        raise ProfileError("BAD_NUMBER", f"{name} must be {'zero or more' if allow_zero else 'more than zero'}")
    return d


# ---------------------------------------------------------------- profile
def get_profile(db: Any) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM user_profile WHERE id='main'")
    if not row:
        db.execute("INSERT OR IGNORE INTO user_profile (id) VALUES ('main')")
        row = db.query_one("SELECT * FROM user_profile WHERE id='main'")
    return {
        "available_cash_inr": row["available_cash_inr"],
        "available_cash_usdt": row["available_cash_usdt"],
        "protected_savings": row["protected_savings"],
        "monthly_investment": row["monthly_investment"],
        "risk_tolerance": row["risk_tolerance"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
        "paper_only": True,
    }


def update_profile(db: Any, payload: dict[str, Any]) -> dict[str, Any]:
    current = get_profile(db)
    inr = _dec(payload.get("available_cash_inr", current["available_cash_inr"]), "available_cash_inr")
    usdt = _dec(payload.get("available_cash_usdt", current["available_cash_usdt"]), "available_cash_usdt")
    savings = _dec(payload.get("protected_savings", current["protected_savings"]), "protected_savings")
    monthly = payload.get("monthly_investment", current["monthly_investment"])
    if monthly in ("", None):
        monthly = None
    else:
        monthly = str(_dec(monthly, "monthly_investment"))
    risk = str(payload.get("risk_tolerance", current["risk_tolerance"]) or "MEDIUM").upper()
    if risk not in ("LOW", "MEDIUM", "HIGH"):
        raise ProfileError("BAD_RISK_TOLERANCE", "risk_tolerance must be LOW, MEDIUM or HIGH")
    notes = (payload.get("notes", current["notes"]) or "")[:500] or None
    db.execute(
        "UPDATE user_profile SET available_cash_inr=?, available_cash_usdt=?, protected_savings=?, monthly_investment=?, risk_tolerance=?, notes=?, updated_at=? WHERE id='main'",
        (str(inr), str(usdt), str(savings), monthly, risk, notes, iso(utcnow())),
    )
    return get_profile(db)


# ---------------------------------------------------------------- holdings
def _find_instrument(db: Any, symbol: str, market: str | None = None) -> dict[str, Any] | None:
    sym = symbol.strip().upper()
    if not sym:
        return None
    candidates = [sym]
    if market == "CRYPTO" or not market:
        candidates.append(f"{sym}_USDT")
    if market == "CRYPTO":
        candidates.append(f"{sym}_USDT")
    for cand in candidates:
        row = db.query_one("SELECT * FROM instruments WHERE upper(symbol)=?", (cand,))
        if row:
            return row
    row = db.query_one("SELECT * FROM instruments WHERE upper(name)=?", (symbol.strip(),))
    return row


def list_holdings(db: Any) -> list[dict[str, Any]]:
    return db.query("SELECT * FROM holdings ORDER BY rowid")


def add_holding(db: Any, payload: dict[str, Any]) -> dict[str, Any]:
    symbol = str(payload.get("symbol") or "").strip().upper()
    if not symbol:
        raise ProfileError("SYMBOL_REQUIRED", "Enter an instrument symbol")
    qty = _dec(payload.get("quantity"), "quantity", allow_zero=False)
    avg_cost = _dec(payload.get("avg_cost"), "avg_cost", allow_zero=False)
    inst = _find_instrument(db, symbol, payload.get("market"))
    market = inst["market"] if inst else str(payload.get("market") or "IN_STOCK").upper()
    if market not in ("IN_STOCK", "IN_INDEX", "CRYPTO"):
        market = "IN_STOCK"
    name = (inst["name"] if inst else (payload.get("name") or symbol))[:120]
    hid = _id("hold")
    now = iso(utcnow())
    db.execute(
        "INSERT INTO holdings (id, instrument_id, symbol, name, market, quantity, avg_cost, bought_on, notes, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            hid,
            inst["id"] if inst else None,
            inst["symbol"] if inst else symbol,
            name,
            market,
            str(qty),
            str(avg_cost),
            (payload.get("bought_on") or None),
            (payload.get("notes") or None),
            now,
            now,
        ),
    )
    row = db.query_one("SELECT * FROM holdings WHERE id=?", (hid,))
    row["linked"] = bool(inst)
    if not inst:
        row["warning"] = "This symbol is not in the loaded universe. It is kept, but no live price or AI view is available."
    return row


def delete_holding(db: Any, holding_id: str) -> bool:
    cur = db.execute("DELETE FROM holdings WHERE id=?", (holding_id,))
    return cur.rowcount > 0


# ---------------------------------------------------------------- watchlists
def list_watchlists(db: Any) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM watchlists ORDER BY created_at, id")
    out = []
    for w in rows:
        items = db.query(
            "SELECT wi.instrument_id, wi.added_at, i.symbol, i.name, i.market, i.metadata_json FROM watchlist_items wi JOIN instruments i ON i.id=wi.instrument_id WHERE wi.watchlist_id=? ORDER BY wi.rowid",
            (w["id"],),
        )
        for it in items:
            meta = json.loads(it.pop("metadata_json") or "{}")
            it["asset_class"] = meta.get("asset_class") or ("CRYPTO" if it["market"] == "CRYPTO" else "STOCK")
        out.append({"id": w["id"], "name": w["name"], "created_at": w["created_at"], "items": items})
    return out


def create_watchlist(db: Any, name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if not name or len(name) > 60:
        raise ProfileError("BAD_NAME", "Watchlist name must be 1 to 60 characters")
    existing = db.query_one("SELECT id FROM watchlists WHERE name=?", (name,))
    if existing:
        raise ProfileError("DUPLICATE_NAME", "A watchlist with this name already exists")
    wid = _id("wl")
    db.execute("INSERT INTO watchlists (id, name) VALUES (?,?)", (wid, name))
    return {"id": wid, "name": name, "items": []}


def add_watchlist_item(db: Any, watchlist_id: str, instrument_id: str) -> dict[str, Any]:
    if not db.query_one("SELECT id FROM watchlists WHERE id=?", (watchlist_id,)):
        raise ProfileError("WATCHLIST_NOT_FOUND", "Watchlist was not found")
    if not db.query_one("SELECT id FROM instruments WHERE id=?", (instrument_id,)):
        raise ProfileError("INSTRUMENT_NOT_FOUND", "Instrument was not found")
    db.execute("INSERT OR IGNORE INTO watchlist_items (watchlist_id, instrument_id) VALUES (?,?)", (watchlist_id, instrument_id))
    return {"watchlist_id": watchlist_id, "instrument_id": instrument_id, "added": True}


def remove_watchlist_item(db: Any, watchlist_id: str, instrument_id: str) -> bool:
    cur = db.execute("DELETE FROM watchlist_items WHERE watchlist_id=? AND instrument_id=?", (watchlist_id, instrument_id))
    return cur.rowcount > 0


def delete_watchlist(db: Any, watchlist_id: str) -> bool:
    if watchlist_id == "wl_default":
        raise ProfileError("PROTECTED_WATCHLIST", "The default watchlist cannot be deleted")
    cur = db.execute("DELETE FROM watchlists WHERE id=?", (watchlist_id,))
    return cur.rowcount > 0


def watchlist_for_instrument(db: Any, instrument_id: str) -> list[str]:
    rows = db.query("SELECT watchlist_id FROM watchlist_items WHERE instrument_id=?", (instrument_id,))
    return [r["watchlist_id"] for r in rows]


# ---------------------------------------------------------------- search
def search(db: Any, query: str, limit: int = 20) -> list[dict[str, Any]]:
    q = (query or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    rows = db.query(
        """
        SELECT i.id, i.symbol, i.name, i.market, i.sector, i.metadata_json,
               (SELECT c.close FROM candles c WHERE c.instrument_id=i.id AND c.timeframe='1d' ORDER BY c.open_time DESC LIMIT 1) AS price
        FROM instruments i
        WHERE i.symbol LIKE ? OR i.name LIKE ?
        ORDER BY CASE WHEN upper(i.symbol)=upper(?) THEN 0 WHEN upper(i.symbol) LIKE upper(?) THEN 1 ELSE 2 END, i.symbol
        LIMIT ?
        """,
        (like, like, q, q + "%", limit),
    )
    out = []
    for r in rows:
        meta = json.loads(r.pop("metadata_json") or "{}")
        r["asset_class"] = meta.get("asset_class") or ("CRYPTO" if r["market"] == "CRYPTO" else "STOCK")
        r["demo"] = bool(meta.get("demo"))
        out.append(r)
    return out


# ---------------------------------------------------------------- portfolio intelligence
def _holding_rows(db: Any) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT h.*, i.sector, i.metadata_json, i.status FROM holdings h LEFT JOIN instruments i ON i.id=h.instrument_id ORDER BY h.rowid"
    )
    out = []
    for r in rows:
        meta = json.loads(r.pop("metadata_json") or "{}") if r.get("metadata_json") else {}
        r["asset_class"] = meta.get("asset_class") or ("CRYPTO" if r["market"] == "CRYPTO" else "STOCK")
        out.append(r)
    return out


def portfolio(db: Any, settings: dict[str, Any], currency: str | None = None) -> dict[str, Any]:
    """Portfolio analytics with holdings, AI holding views, opportunities, and cash ideas.

    No currency conversion is applied: INR and USDT are reported separately.
    """
    profile = get_profile(db)
    all_rows = _holding_rows(db)
    wanted = currency.upper() if currency else None
    buckets: dict[str, dict[str, Any]] = {}
    for cur, cash, tol in (
        ("INR", profile["available_cash_inr"], profile["risk_tolerance"]),
        ("USDT", profile["available_cash_usdt"], profile["risk_tolerance"]),
    ):
        if wanted and cur != wanted:
            continue
        rows = [r for r in all_rows if (("USDT" if r["market"] == "CRYPTO" else "INR") == cur)]
        enriched: list[dict[str, Any]] = []
        for r in rows:
            qty = D(r["quantity"])
            avg = D(r["avg_cost"])
            best = db.query_one(
                "SELECT close, open_time FROM candles WHERE instrument_id=? AND timeframe='1d' ORDER BY open_time DESC LIMIT 1",
                (r["instrument_id"],),
            ) if r["instrument_id"] else None
            prev = db.query_one(
                "SELECT close FROM candles WHERE instrument_id=? AND timeframe='1d' ORDER BY open_time DESC LIMIT 1 OFFSET 1",
                (r["instrument_id"],),
            ) if r["instrument_id"] else None
            price = D(best["close"]) if best else avg
            value = qty * price
            cost = qty * avg
            pnl = value - cost
            pnl_pct = (pnl / cost * 100) if cost > 0 else D("0")
            day_change_pct = None
            if best and prev and D(prev["close"]) > 0:
                day_change_pct = float((D(best["close"]) / D(prev["close"]) - 1) * 100)
            enriched.append(
                {
                    "id": r["id"],
                    "instrument_id": r["instrument_id"],
                    "symbol": r["symbol"],
                    "name": r["name"],
                    "market": r["market"],
                    "asset_class": r["asset_class"],
                    "sector": r["sector"] or ("Crypto" if r["market"] == "CRYPTO" else "Other"),
                    "quantity": r["quantity"],
                    "avg_cost": r["avg_cost"],
                    "price": str(price),
                    "price_as_of": best["open_time"] if best else None,
                    "price_available": bool(best),
                    "value": float(value),
                    "cost": float(cost),
                    "pnl": str(round(pnl, 2)),
                    "pnl_pct": str(round(pnl_pct, 2)),
                    "day_change_pct": round(day_change_pct, 2) if day_change_pct is not None else None,
                    "bought_on": r["bought_on"],
                }
            )
        core_rows = [
            {
                "symbol": h["symbol"],
                "market": h["market"],
                "sector": h["sector"],
                "asset_class": h["asset_class"],
                "quantity": float(D(h["quantity"])),
                "avg_cost": float(D(h["avg_cost"])),
                "price": float(D(h["price"])),
                "value": h["value"],
            }
            for h in enriched
        ]
        analytics = portfolio_core.analyse_portfolio(
            core_rows,
            available_cash=float(D(cash)),
            protected_savings=float(D(profile["protected_savings"])),
            risk_tolerance=tol,
        )
        total = analytics["total_holdings_value"]
        for h in enriched:
            h["weight_pct"] = round(h["value"] / total * 100.0, 2) if total > 0 else 0.0
        # AI holding views: portfolio actions, separate from new-purchase ideas.
        insights: list[dict[str, Any]] = []
        underperformers: list[dict[str, Any]] = []
        for h in enriched:
            if float(D(h["pnl_pct"])) < 0:
                underperformers.append({"symbol": h["symbol"], "pnl_pct": h["pnl_pct"], "pnl": h["pnl"]})
            if not h["instrument_id"]:
                insights.append(
                    {
                        "symbol": h["symbol"],
                        "action": "NO_DATA",
                        "reason": "Price history is not loaded for this symbol. The AI cannot judge it.",
                        "label": None,
                    }
                )
                continue
            inst_row = db.query_one("SELECT * FROM instruments WHERE id=?", (h["instrument_id"],))
            if not inst_row:
                continue
            inst = scan_service.row_to_instrument(inst_row)
            try:
                rec = ai_service.analyse_instrument(db, inst, settings, held=True, live=False)
            except Exception as exc:
                insights.append({"symbol": h["symbol"], "action": "NO_DATA", "reason": f"Analysis failed: {exc}", "label": None})
                continue
            label = rec.get("label")
            action = {"BUY MORE": "ADD", "HOLD": "HOLD", "PARTIAL SELL": "REDUCE", "SELL": "EXIT", "INSIGNIFICANT": "HOLD"}.get(
                label or "", "HOLD"
            )
            if label in ("DATA_STALE", "INSUFFICIENT_DATA", "DATA_UNAVAILABLE"):
                action = "NO_DATA"
            insights.append(
                {
                    "symbol": h["symbol"],
                    "instrument_id": h["instrument_id"],
                    "action": action,
                    "label": label,
                    "rule_id": rec.get("rule_id"),
                    "score": rec.get("score"),
                    "confidence": rec.get("confidence"),
                    "reasons": rec.get("reasons"),
                    "invalidation": rec.get("invalidation"),
                    "reason": (rec.get("explanation") or {}).get("text", "").split("\n")[0] if rec.get("explanation") else "",
                }
            )
        held_ids = {h["instrument_id"] for h in enriched if h["instrument_id"]}
        opportunities = []
        for rec_row in scan_service.latest_recommendations(db, limit=200):
            if rec_row.get("label") not in ("BUY", "BUY MORE", "WATCHLIST"):
                continue
            if rec_row["instrument_id"] in held_ids:
                continue
            rec_currency = "USDT" if rec_row["market"] == "CRYPTO" else "INR"
            if rec_currency != cur:
                continue
            opportunities.append(
                {
                    "instrument_id": rec_row["instrument_id"],
                    "symbol": rec_row["symbol"],
                    "name": rec_row["name"],
                    "label": rec_row["label"],
                    "score": rec_row.get("score"),
                    "confidence": rec_row.get("confidence"),
                    "entry_zone_low": rec_row.get("entry_zone_low"),
                    "entry_zone_high": rec_row.get("entry_zone_high"),
                }
            )
            if len(opportunities) >= 8:
                break
        cash_idea = portfolio_core.cash_suggestion(
            available_cash=float(D(cash)),
            total_holdings=total,
            risk_tolerance=tol,
            num_ideas=max(1, len([o for o in opportunities if o["label"] in ("BUY", "WATCHLIST")]) or 3),
        )
        buckets[cur] = {
            "currency": cur,
            "holdings": enriched,
            "analytics": analytics,
            "holding_insights": insights,
            "underperformers": sorted(underperformers, key=lambda x: float(x["pnl_pct"]))[:5],
            "opportunities": opportunities,
            "cash_suggestion": cash_idea,
        }
    return {
        "profile": {k: v for k, v in profile.items() if k not in ("protected_savings",)},
        "protected_savings": profile["protected_savings"],
        "currencies": buckets,
        "note": "INR and USDT values are kept separate. No currency conversion is assumed. Actions on holdings are separate from new-purchase ideas.",
        "paper_only": True,
    }
