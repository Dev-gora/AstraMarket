"""Paper trading service. Simulated orders only; no broker code exists in this project."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

from ..adapters.database import Database
from ..core.models import iso, utcnow
from ..core.money import D, ZERO, floor_to_step, round2
from ..core.paper import PaperAccount, PaperError, Position

PAPER_ONLY_NOTE = "Paper trading only. Orders are simulated and never sent to a broker."


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def _account_row(db: Database, account_id: str) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM paper_accounts WHERE id=?", (account_id,))
    if not row:
        raise PaperError("ACCOUNT_NOT_FOUND", "Paper account was not found")
    return row


def load_engine(db: Database, account_id: str) -> PaperAccount:
    row = _account_row(db, account_id)
    ledger_rows = db.query("SELECT * FROM paper_cash_ledger WHERE account_id=? ORDER BY rowid ASC", (account_id,))
    fill_rows = db.query("SELECT * FROM paper_fills WHERE account_id=? ORDER BY rowid ASC", (account_id,))
    tax_rows = db.query("SELECT * FROM paper_tax_entries WHERE account_id=? ORDER BY rowid ASC", (account_id,))
    pos_rows = db.query("SELECT * FROM paper_positions WHERE account_id=?", (account_id,))
    engine = PaperAccount(
        id=account_id,
        currency=row["currency"],
        market="CRYPTO" if row["currency"] == "USDT" else "IN_STOCK",
        tick=D("0.0001") if row["currency"] == "USDT" else D("0.05"),
        step=D("0.0001") if row["currency"] == "USDT" else D("1"),
        min_qty=D("0.0001") if row["currency"] == "USDT" else D("1"),
        cash=sum((D(e["amount"]) for e in ledger_rows), ZERO),
        starting_cash=D(row["starting_cash"]),
    )
    engine.ledger = ledger_rows
    engine.fills = fill_rows
    engine.tax_entries = tax_rows
    engine.realized_pl = sum((D(f.get("realized_pl") or "0") for f in fill_rows if f["side"] == "SELL"), ZERO)
    for p in pos_rows:
        engine.positions[p["instrument_id"]] = Position(
            instrument_id=p["instrument_id"],
            quantity=D(p["quantity"]),
            avg_cost=D(p["avg_cost"]),
            realized_pl=D(p["realized_pl"]),
            working_stop=D(p["working_stop"]) if p["working_stop"] else None,
            target_1=D(p["target_1"]) if p["target_1"] else None,
            target_2=D(p["target_2"]) if p["target_2"] else None,
            initial_risk=D(p["initial_risk"]) if p["initial_risk"] else None,
            linked_prediction_id=p["linked_prediction_id"],
        )
    engine._seq = len(ledger_rows) + len(fill_rows) + 10
    return engine


def ensure_main_accounts(db: Database, settings: dict[str, Any]) -> list[dict[str, Any]]:
    risk = settings["risk"]
    wanted = [
        ("acc_main_inr", "Paper Main (INR)", "INR", str(risk.get("capital_inr", "100000"))),
        ("acc_main_usdt", "Paper Main (USDT)", "USDT", str(risk.get("capital_usdt", "1000"))),
    ]
    now = iso(utcnow())
    for acc_id, name, currency, starting in wanted:
        existing = db.query_one("SELECT id FROM paper_accounts WHERE id=?", (acc_id,))
        if existing:
            continue
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO paper_accounts (id, name, account_type, currency, starting_cash, opened_at) VALUES (?,?,?,?,?,?)",
                (acc_id, name, "MAIN", currency, starting, now),
            )
            conn.execute(
                "INSERT INTO paper_cash_ledger (id, account_id, entry_type, amount, currency, note, occurred_at) VALUES (?,?,?,?,?,?,?)",
                (_id("led"), acc_id, "OPENING", starting, currency, "Opening paper cash", now),
            )
    return list_accounts(db)


def list_accounts(db: Database) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM paper_accounts ORDER BY id")
    out: list[dict[str, Any]] = []
    for r in rows:
        cash = sum((D(e["amount"]) for e in db.query("SELECT amount FROM paper_cash_ledger WHERE account_id=?", (r["id"],))), ZERO)
        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "account_type": r["account_type"],
                "currency": r["currency"],
                "starting_cash": r["starting_cash"],
                "status": r["status"],
                "cash": str(round2(cash)),
                "opened_at": r["opened_at"],
                "paper_only": True,
            }
        )
    return out


def place_order(
    db: Database,
    *,
    account_id: str,
    instrument_id: str,
    side: str,
    quantity: str | Decimal,
    price: str | Decimal | None = None,
    at: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Place a simulated MARKET order at the given or latest stored price. Paper only."""
    side = side.upper()
    if side not in ("BUY", "SELL"):
        raise PaperError("BAD_SIDE", "Side must be BUY or SELL")
    if idempotency_key:
        existing = db.query_one("SELECT * FROM paper_orders WHERE idempotency_key=?", (idempotency_key,))
        if existing:
            fill = db.query_one("SELECT * FROM paper_fills WHERE order_id=?", (existing["id"],))
            return {"replayed": True, "order": existing, "fill": fill, "paper_only": True}
    account_row = _account_row(db, account_id)
    if account_row["status"] != "ACTIVE":
        raise PaperError("ACCOUNT_ARCHIVED", "This paper account is archived")
    inst = db.query_one("SELECT * FROM instruments WHERE id=?", (instrument_id,))
    if not inst:
        raise PaperError("INSTRUMENT_NOT_FOUND", "Instrument was not found")
    needed_currency = "USDT" if inst["market"] == "CRYPTO" else "INR"
    if needed_currency != account_row["currency"]:
        raise PaperError("CURRENCY_MISMATCH", f"This instrument trades in {needed_currency}. Use a {needed_currency} paper account.")
    if inst["status"] != "ACTIVE":
        raise PaperError("INSTRUMENT_NOT_TRADABLE", "This instrument is not active")
    if inst["market"] == "CRYPTO" and (inst.get("quote_asset") or "").upper() not in ("USDT", ""):
        raise PaperError("QUOTE_NOT_ALLOWED", "Only USDT-quoted crypto pairs are allowed")
    qty = D(quantity)
    step = D(inst["qty_step"] or ("0.0001" if inst["market"] == "CRYPTO" else "1"))
    if qty <= 0 or qty != floor_to_step(qty, step):
        raise PaperError("BAD_STEP", f"Quantity must be a positive multiple of {step}")
    if price is None:
        bar = db.query_one(
            "SELECT close, open_time FROM candles WHERE instrument_id=? AND timeframe='1d' ORDER BY open_time DESC LIMIT 1",
            (instrument_id,),
        )
        if not bar:
            raise PaperError("NO_PRICE", "No stored price is available. Load data or give a price.")
        price_d = D(bar["close"])
    else:
        price_d = D(price)
    if price_d <= 0:
        raise PaperError("BAD_PRICE", "Price must be positive")

    now = at or iso(utcnow())
    engine = load_engine(db, account_id)
    before_ledger = len(engine.ledger)
    before_tax = len(engine.tax_entries)
    try:
        if side == "BUY":
            fill = engine.buy(instrument_id, qty, price_d, now, reason="MANUAL")
        else:
            fill = engine.sell(instrument_id, qty, price_d, now, reason="MANUAL")
    except PaperError:
        raise
    if engine.invariant_check():
        raise PaperError("INVARIANT_FAILED", "Paper accounting check failed. Order was not saved.")
    new_ledger = engine.ledger[before_ledger:]
    new_tax = engine.tax_entries[before_tax:]
    order_id = fill["order_id"]
    costs = fill["costs"]
    ts = now
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO paper_orders (id, account_id, instrument_id, side, order_type, quantity, status,
                                      idempotency_key, status_history_json, created_at, updated_at, filled_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order_id,
                account_id,
                instrument_id,
                side,
                "MARKET",
                str(qty),
                "FILLED",
                idempotency_key,
                json.dumps([{"status": "PENDING", "at": ts}, {"status": "FILLED", "at": ts}]),
                ts,
                ts,
                ts,
            ),
        )
        conn.execute(
            """
            INSERT INTO paper_fills (id, order_id, account_id, instrument_id, side, quantity, price, slippage,
                brokerage, stt, exchange_charge, sebi_charge, stamp_duty, gst, exchange_fee, other_fees,
                total_costs, cost_preset, fill_bar_time, fill_reason, realized_pl, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                fill["id"],
                order_id,
                account_id,
                instrument_id,
                side,
                str(qty),
                str(price_d),
                costs["slippage"],
                costs["brokerage"],
                costs["stt"],
                costs["exchange"],
                costs["sebi"],
                costs["stamp"],
                costs["gst"],
                costs["exchange_fee"],
                str(round2(D(costs["dp"]) + D(costs["dp_gst"]) + D(costs["other"]))),
                costs["total_costs"],
                costs["preset"],
                fill["fill_bar_time"],
                "MANUAL",
                fill.get("realized_pl"),
                ts,
            ),
        )
        for e in new_ledger:
            conn.execute(
                """
                INSERT INTO paper_cash_ledger (id, account_id, entry_type, amount, currency, linked_fill_id, note, occurred_at, created_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    e["id"],
                    account_id,
                    e["entry_type"],
                    e["amount"],
                    e["currency"],
                    e.get("linked_fill_id"),
                    e.get("note", ""),
                    e["occurred_at"],
                    ts,
                ),
            )
        for t in new_tax:
            conn.execute(
                """
                INSERT INTO paper_tax_entries (id, account_id, tax_type, amount, currency, linked_fill_id, occurred_at, created_at)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (t["id"], account_id, t["tax_type"], t["amount"], t["currency"], t["linked_fill_id"], t["occurred_at"], ts),
            )
        pos = engine.positions.get(instrument_id)
        if pos is not None:
            opened_at = (
                db.query_one(
                    "SELECT opened_at FROM paper_positions WHERE account_id=? AND instrument_id=?",
                    (account_id, instrument_id),
                )
                or {}
            ).get("opened_at")
            if pos.quantity == 0:
                conn.execute(
                    "DELETE FROM paper_positions WHERE account_id=? AND instrument_id=?",
                    (account_id, instrument_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO paper_positions (account_id, instrument_id, quantity, avg_cost, realized_pl, currency,
                        working_stop, target_1, target_2, initial_risk, linked_prediction_id, opened_at, updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(account_id, instrument_id) DO UPDATE SET quantity=excluded.quantity, avg_cost=excluded.avg_cost,
                        realized_pl=excluded.realized_pl, working_stop=excluded.working_stop, target_1=excluded.target_1,
                        target_2=excluded.target_2, initial_risk=excluded.initial_risk, updated_at=excluded.updated_at
                    """,
                    (
                        account_id,
                        instrument_id,
                        str(pos.quantity),
                        str(pos.avg_cost),
                        str(round2(pos.realized_pl)),
                        engine.currency,
                        str(pos.working_stop) if pos.working_stop else None,
                        str(pos.target_1) if pos.target_1 else None,
                        str(pos.target_2) if pos.target_2 else None,
                        str(pos.initial_risk) if pos.initial_risk else None,
                        pos.linked_prediction_id,
                        opened_at or ts,
                        ts,
                    ),
                )
        conn.execute(
            "INSERT INTO audit_log (event_type, actor, details_json) VALUES ('PAPER_ORDER','USER',?)",
            (json.dumps({"order_id": order_id, "side": side, "qty": str(qty), "price": str(price_d), "paper_only": True}),),
        )
    order_row = db.query_one("SELECT * FROM paper_orders WHERE id=?", (order_id,))
    return {
        "replayed": False,
        "order": order_row,
        "fill": fill,
        "realized_pl": fill.get("realized_pl"),
        "cash_after": str(round2(engine.cash)),
        "paper_only": True,
        "note": PAPER_ONLY_NOTE,
    }


def positions_view(db: Database, account_id: str) -> list[dict[str, Any]]:
    rows = db.query(
        """
        SELECT pp.*, i.symbol, i.name, i.market, i.tick_size,
               (SELECT c.close FROM candles c WHERE c.instrument_id = pp.instrument_id AND c.timeframe='1d'
                ORDER BY c.open_time DESC LIMIT 1) AS mark_price,
               (SELECT c.open_time FROM candles c WHERE c.instrument_id = pp.instrument_id AND c.timeframe='1d'
                ORDER BY c.open_time DESC LIMIT 1) AS mark_time
        FROM paper_positions pp JOIN instruments i ON i.id = pp.instrument_id
        WHERE pp.account_id = ? ORDER BY i.symbol
        """,
        (account_id,),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        qty = D(r["quantity"])
        avg = D(r["avg_cost"])
        mark = D(r["mark_price"]) if r["mark_price"] else avg
        unreal = (mark - avg) * qty
        item = {
            "account_id": r["account_id"],
            "instrument_id": r["instrument_id"],
            "symbol": r["symbol"],
            "quantity": r["quantity"],
            "avg_cost": r["avg_cost"],
            "mark_price": str(mark),
            "mark_time": r["mark_time"],
            "market_value": str(round2(qty * mark)),
            "unrealized_pl": str(round2(unreal)),
            "unrealized_pct": str(round2(unreal / (avg * qty) * 100)) if avg * qty > 0 else None,
            "working_stop": r["working_stop"],
            "target_1": r["target_1"],
            "target_2": r["target_2"],
            "initial_risk": r["initial_risk"],
            "paper_only": True,
        }
        if r["initial_risk"] and D(r["initial_risk"]) > 0:
            item["open_r"] = str(round(unreal / D(r["initial_risk"]), 3))
        out.append(item)
    return out


def trades_view(db: Database, account_id: str) -> list[dict[str, Any]]:
    return db.query("SELECT * FROM paper_fills WHERE account_id=? ORDER BY rowid ASC", (account_id,))


def cash_ledger_view(db: Database, account_id: str) -> list[dict[str, Any]]:
    return db.query("SELECT * FROM paper_cash_ledger WHERE account_id=? ORDER BY rowid ASC", (account_id,))


def set_position_plan(
    db: Database,
    *,
    account_id: str,
    instrument_id: str,
    stop: str | Decimal | None = None,
    target_1: str | Decimal | None = None,
    target_2: str | Decimal | None = None,
) -> dict[str, Any]:
    """Attach a stop-loss and targets to an open paper position. Paper only."""
    pos = db.query_one(
        "SELECT * FROM paper_positions WHERE account_id=? AND instrument_id=? AND CAST(quantity AS REAL) > 0",
        (account_id, instrument_id),
    )
    if not pos:
        raise PaperError("POSITION_NOT_FOUND", "No open paper position was found for this instrument")
    avg = D(pos["avg_cost"])
    qty = D(pos["quantity"])
    new_stop = D(str(stop)) if stop is not None else (D(pos["working_stop"]) if pos.get("working_stop") else None)
    new_t1 = D(str(target_1)) if target_1 is not None else (D(pos["target_1"]) if pos.get("target_1") else None)
    new_t2 = D(str(target_2)) if target_2 is not None else (D(pos["target_2"]) if pos.get("target_2") else None)
    if new_stop is not None and (new_stop <= 0 or new_stop >= avg):
        raise PaperError("BAD_STOP", "Stop must be above zero and below the average cost")
    if new_t1 is not None and new_t1 <= avg:
        raise PaperError("BAD_TARGET", "Target must be above the average cost")
    if new_t2 is not None and new_t1 is not None and new_t2 <= new_t1:
        raise PaperError("BAD_TARGET", "Second target must be above the first target")
    initial_risk = str(round2((avg - new_stop) * qty)) if new_stop is not None and avg > new_stop else pos.get("initial_risk")
    db.execute(
        "UPDATE paper_positions SET working_stop=?, target_1=?, target_2=?, initial_risk=?, updated_at=? WHERE account_id=? AND instrument_id=?",
        (
            str(new_stop) if new_stop is not None else None,
            str(new_t1) if new_t1 is not None else None,
            str(new_t2) if new_t2 is not None else None,
            initial_risk,
            iso(utcnow()),
            account_id,
            instrument_id,
        ),
    )
    return {"account_id": account_id, "instrument_id": instrument_id, "working_stop": str(new_stop) if new_stop else None, "target_1": str(new_t1) if new_t1 else None, "target_2": str(new_t2) if new_t2 else None, "initial_risk": initial_risk, "paper_only": True}


def reset_account(db: Database, account_id: str, reason: str = "USER_RESET") -> dict[str, Any]:
    """Archive the old account (history kept) and create a fresh linked account."""
    old = _account_row(db, account_id)
    new_id = _id("acc")
    now = iso(utcnow())
    with db.transaction() as conn:
        conn.execute(
            "UPDATE paper_accounts SET status='ARCHIVED', archived_reason=?, archived_at=? WHERE id=?",
            (reason, now, account_id),
        )
        conn.execute(
            """
            INSERT INTO paper_accounts (id, name, account_type, currency, starting_cash, opened_at, reset_from_account_id)
            VALUES (?,?,?,?,?,?,?)
            """,
            (new_id, old["name"] + " (reset)", "MAIN", old["currency"], old["starting_cash"], now, account_id),
        )
        conn.execute(
            "INSERT INTO paper_cash_ledger (id, account_id, entry_type, amount, currency, note, occurred_at) VALUES (?,?,?,?,?,?,?)",
            (_id("led"), new_id, "OPENING", old["starting_cash"], old["currency"], "Opening paper cash after reset", now),
        )
        conn.execute(
            "INSERT INTO audit_log (event_type, actor, details_json) VALUES ('PAPER_ACCOUNT_RESET','USER',?)",
            (json.dumps({"archived_account_id": account_id, "new_account_id": new_id, "reason": reason}),),
        )
    return {"archived_account_id": account_id, "new_account_id": new_id, "paper_only": True}
