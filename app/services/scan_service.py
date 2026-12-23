"""Scan pipeline persistence, ledger operations, and evaluation."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from ..adapters.database import Database
from ..core import ledger as ledger_core
from ..core.models import Candle, Instrument, iso, parse_iso, utcnow
from ..core.money import D
from .demo import DEMO_FLAG, DEMO_DISCLAIMER, demo_instruments, demo_series, demo_start_date

SCAN_DEFAULT_BAND_PCT = {"IN_STOCK": "1.0", "IN_INDEX": "1.0", "CRYPTO": "2.0"}
PREDICTION_SNAPSHOT_VERSION = "snapshot-1.0.0"


def _now() -> str:
    return iso(utcnow())


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def upsert_instrument(db: Database, inst: Instrument) -> None:
    db.execute(
        """
        INSERT INTO instruments (id, market, exchange, symbol, name, currency, timezone, status, tick_size, qty_step,
                                 min_qty, min_value, sector, is_beginner_universe, metadata_json)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name, status=excluded.status, tick_size=excluded.tick_size,
            qty_step=excluded.qty_step, min_qty=excluded.min_qty, min_value=excluded.min_value,
            sector=excluded.sector, metadata_json=excluded.metadata_json, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
        """,
        (
            inst.id,
            inst.market,
            inst.exchange,
            inst.symbol,
            inst.name,
            inst.currency,
            inst.timezone,
            inst.status,
            str(inst.tick_size),
            str(inst.qty_step),
            str(inst.min_qty),
            str(inst.min_value),
            inst.sector,
            1 if inst.is_beginner_universe else 0,
            json.dumps(inst.metadata),
        ),
    )


def row_to_instrument(row: dict[str, Any]) -> Instrument:
    return Instrument(
        id=row["id"],
        market=row["market"],
        exchange=row["exchange"],
        symbol=row["symbol"],
        name=row["name"],
        currency=row["currency"],
        timezone=row["timezone"],
        status=row["status"],
        tick_size=D(row["tick_size"] or "0.05"),
        qty_step=D(row["qty_step"] or "1"),
        min_qty=D(row["min_qty"] or "1"),
        min_value=D(row["min_value"] or "0"),
        sector=row["sector"],
        is_beginner_universe=bool(row["is_beginner_universe"]),
        metadata=json.loads(row["metadata_json"]) if row["metadata_json"] else {},
    )


def save_candles(db: Database, instrument_id: str, candles: list[Candle], timeframe: str = "1d") -> int:
    written = 0
    bar_span = timedelta(days=1)
    with db.transaction() as conn:
        for c in candles:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO candles (instrument_id, timeframe, open_time, open, high, low, close, volume,
                                               is_final, source, known_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    instrument_id,
                    timeframe,
                    iso(c.open_time),
                    str(c.open),
                    str(c.high),
                    str(c.low),
                    str(c.close),
                    str(c.volume),
                    1 if c.is_final else 0,
                    c.source,
                    iso(c.open_time + bar_span),
                ),
            )
            written += cur.rowcount
    return written


def load_candles(db: Database, instrument_id: str, timeframe: str = "1d", end_time: str | None = None) -> list[Candle]:
    sql = (
        "SELECT open_time, open, high, low, close, volume, source, is_final FROM candles "
        "WHERE instrument_id=? AND timeframe=? "
    )
    params: list[Any] = [instrument_id, timeframe]
    if end_time:
        sql += "AND open_time <= ? "
        params.append(end_time)
    sql += "ORDER BY open_time ASC, source ASC"
    rows = db.query(sql, params)
    # A candle may exist from more than one source. Keep one per open_time, preferring the first source.
    seen: set[str] = set()
    out: list[Candle] = []
    for r in rows:
        if r["open_time"] in seen:
            continue
        seen.add(r["open_time"])
        out.append(
            Candle(
                open_time=parse_iso(r["open_time"]),
                open=D(r["open"]),
                high=D(r["high"]),
                low=D(r["low"]),
                close=D(r["close"]),
                volume=D(r["volume"]),
                source=r["source"],
                is_final=bool(r["is_final"]),
            )
        )
    return out


def load_instruments(db: Database) -> list[Instrument]:
    return [row_to_instrument(r) for r in db.query("SELECT * FROM instruments ORDER BY market, symbol")]


def load_demo_data(db: Database) -> dict[str, Any]:
    instruments = demo_instruments()
    start = demo_start_date()
    inserted = 0
    for inst in instruments:
        upsert_instrument(db, inst)
        candles = demo_series(inst.id, start)
        inserted += save_candles(db, inst.id, candles)
        db.execute(
            "INSERT OR IGNORE INTO source_health (source, status) VALUES (?, 'UNKNOWN')",
            (DEMO_FLAG,),
        )
        db.execute(
            "UPDATE source_health SET status='OK', last_success_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'), last_error=NULL WHERE source=?",
            (DEMO_FLAG,),
        )
    db.execute(
        "INSERT INTO audit_log (event_type, actor, details_json) VALUES ('DEMO_LOADED','USER',?)",
        (json.dumps({"instruments": len(instruments), "candles_inserted": inserted, "source": DEMO_FLAG}),),
    )
    return {
        "instruments": len(instruments),
        "candles_inserted": inserted,
        "source": DEMO_FLAG,
        "disclaimer": DEMO_DISCLAIMER,
    }


def _direction_bias(label: str) -> str:
    if label in ("BUY", "BUY MORE", "WATCHLIST"):
        return "BULLISH"
    if label in ("SELL", "PARTIAL SELL"):
        return "BEARISH"
    return "NEUTRAL"


def _prev_snapshot_hash(db: Database, instrument_id: str) -> str | None:
    row = db.query_one(
        """
        SELECT ps.payload_sha256 FROM prediction_snapshots ps
        JOIN predictions p ON p.id = ps.prediction_id
        WHERE p.instrument_id = ?
        ORDER BY ps.rowid DESC LIMIT 1
        """,
        (instrument_id,),
    )
    return row["payload_sha256"] if row else None


def save_recommendation(
    db: Database,
    record: dict[str, Any],
    instrument: Instrument,
    *,
    horizon_bars: int = 10,
    horizon_label: str = "SWING",
    context: str = "LIVE",
    source_run_type: str = "SCAN",
    source_run_id: str | None = None,
) -> str:
    """Save one never-overwritten prediction with snapshot, event, status, and recommendation rows."""
    now = utcnow()
    as_of_dt = parse_iso(record["as_of"]) if record.get("as_of") else now
    due = as_of_dt + timedelta(days=horizon_bars)
    label = record["label"]
    band = record.get("band_pct") or SCAN_DEFAULT_BAND_PCT.get(instrument.market, "1.0")
    plan = record.get("risk_plan") or {}
    sizing = plan.get("sizing") or {}
    stop_info = plan.get("stop") or {}
    targets = plan.get("targets") or {}
    pred_id = _id("pred")
    event_id = _id("evt")
    payload = dict(record)
    payload["prediction_id"] = pred_id
    payload["instrument_id"] = instrument.id
    payload["horizon_bars"] = horizon_bars
    payload["horizon_label"] = horizon_label
    payload["band_pct"] = band
    payload["context"] = context
    payload_json = ledger_core.canonical_json(payload)
    payload_sha = ledger_core.payload_hash(payload)
    with db.transaction() as conn:
        # Supersede any older ACTIVE live recommendation for the same key.
        active = conn.query(
            """
            SELECT prediction_id FROM prediction_status
            WHERE status='ACTIVE' AND kind='RECOMMENDATION' AND instrument_id=? AND timeframe='1d' AND horizon_label=?
            """,
            (instrument.id, horizon_label),
        ) if context == "LIVE" else []
        for row in active:
            old_event = _id("evt")
            old_at = iso(now)
            conn.execute(
                "INSERT INTO prediction_events (id, prediction_id, event_type, effective_at, details_json) VALUES (?,?,?,?,?)",
                (old_event, row["prediction_id"], "SUPERSEDED", old_at, json.dumps({"superseded_by": pred_id})),
            )
            conn.execute(
                "UPDATE prediction_status SET status='SUPERSEDED', last_event_id=?, updated_at=? WHERE prediction_id=?",
                (old_event, old_at, row["prediction_id"]),
            )
        conn.execute(
            """
            INSERT INTO predictions (id, context, kind, instrument_id, market, timeframe, horizon_bars, horizon_label,
                as_of, created_at, valid_from, valid_until, eval_due_at, band_pct, label, direction_bias,
                composite_score, confidence, source_run_id, source_run_type, created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                pred_id,
                context,
                "RECOMMENDATION",
                instrument.id,
                instrument.market,
                "1d",
                horizon_bars,
                horizon_label,
                iso(as_of_dt),
                iso(now),
                iso(now),
                iso(due),
                iso(due),
                str(band),
                label,
                _direction_bias(label),
                None if record.get("score") is None else str(record["score"]),
                None if record.get("confidence") is None else str(record["confidence"]),
                source_run_id,
                source_run_type,
                "SYSTEM",
            ),
        )
        prev = _prev_snapshot_hash(db, instrument.id)
        conn.execute(
            """
            INSERT INTO prediction_snapshots (prediction_id, snapshot_version, payload_json, payload_sha256, prev_snapshot_sha256)
            VALUES (?,?,?,?,?)
            """,
            (pred_id, PREDICTION_SNAPSHOT_VERSION, payload_json, payload_sha, prev),
        )
        conn.execute(
            "INSERT INTO prediction_events (id, prediction_id, event_type, effective_at, details_json) VALUES (?,?,?,?,?)",
            (event_id, pred_id, "CREATED", iso(now), json.dumps({"label": label})),
        )
        conn.execute(
            """
            INSERT INTO prediction_status (prediction_id, status, last_event_id, updated_at, instrument_id, timeframe, horizon_label, kind)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (pred_id, "ACTIVE", event_id, iso(now), instrument.id, "1d", horizon_label, "RECOMMENDATION"),
        )
        explanation = record.get("explanation") or {}
        conn.execute(
            """
            INSERT INTO recommendations (prediction_id, instrument_id, label, position_context, position_source,
                reason_codes_json, matched_rule_id, composite_score, confidence, confidence_parts_json,
                module_scores_json, weights_used_json, entry_price, entry_zone_low, entry_zone_high, trigger_price,
                stop_price, stop_method, stop_distance_pct, target_1, target_2, rr_t1, rr_primary, r_unit,
                suggested_units, position_value, max_loss, risk_pct, costs_estimate, risk_plan_json,
                evidence_json, invalidation_json, explanation_text, explanation_version)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                pred_id,
                instrument.id,
                label,
                "HELD" if record.get("position_context") == "HELD" else "NOT_HELD",
                record.get("position_source"),
                json.dumps(record.get("reasons", [])),
                record.get("rule_id"),
                None if record.get("score") is None else str(record["score"]),
                None if record.get("confidence") is None else str(record["confidence"]),
                json.dumps(record.get("confidence_parts")) if record.get("confidence_parts") else None,
                json.dumps(record.get("module_scores", {})),
                json.dumps(record.get("weights_used", {})),
                record.get("entry"),
                record.get("entry_zone_low"),
                record.get("entry_zone_high"),
                record.get("entry_zone_low"),
                record.get("stop"),
                stop_info.get("method"),
                stop_info.get("stop_distance_pct"),
                record.get("target_1"),
                record.get("target_2"),
                targets.get("rr_t1"),
                record.get("rr_primary"),
                targets.get("r_unit"),
                record.get("units"),
                sizing.get("entry_value"),
                record.get("max_loss"),
                sizing.get("max_loss_pct"),
                record.get("costs_estimate"),
                json.dumps(plan),
                json.dumps(record.get("evidence", [])),
                json.dumps({"text": record.get("invalidation") or ""}),
                explanation.get("text", ""),
                explanation.get("version", "explanation-1.0.0"),
            ),
        )
    return pred_id


def run_scan(
    db: Database,
    settings: dict[str, Any],
    *,
    horizon_by_market: dict[str, tuple[str, int]] | None = None,
    source_run_type: str = "SCAN",
    return_records: bool = False,
) -> dict[str, Any]:
    """Analyse every stored instrument with enough candles and save the results.

    When return_records is True the summary also carries the full analysis records and
    candles (used by the stock picks engine). The database job row never stores them.
    """
    run_id = _id("scan")
    labels: dict[str, int] = {}
    results: list[dict[str, Any]] = []
    records_out: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    instruments = load_instruments(db)
    held_ids = {
        r["instrument_id"]
        for r in db.query("SELECT instrument_id FROM paper_positions WHERE CAST(quantity AS REAL) > 0")
    }
    for inst in instruments:
        try:
            candles = load_candles(db, inst.id)
            default_label, default_bars = (("SHORT", 5) if inst.market == "CRYPTO" else ("SWING", 10))
            if horizon_by_market and inst.market in horizon_by_market:
                default_label, default_bars = horizon_by_market[inst.market]
            held = inst.id in held_ids
            from .ai_service import analyse_instrument as _analyse_with_ai

            record = _analyse_with_ai(
                db,
                inst,
                settings,
                as_of=iso(candles[-1].open_time) if candles else None,
                held=held,
            )
            record["position_context"] = "HELD" if held else "NOT_HELD"
            record["position_source"] = "PAPER" if held else None
            if inst.metadata.get("demo"):
                record["data_origin"] = DEMO_FLAG
                record["data_disclaimer"] = DEMO_DISCLAIMER
            pred_id = save_recommendation(
                db,
                record,
                inst,
                horizon_bars=default_bars,
                horizon_label=default_label,
                context="LIVE",
                source_run_type=source_run_type,
                source_run_id=run_id,
            )
            record["prediction_id"] = pred_id
            labels[record["label"]] = labels.get(record["label"], 0) + 1
            if return_records:
                records_out.append({"record": record, "instrument": inst, "candles": candles})
            results.append(
                {
                    "prediction_id": pred_id,
                    "instrument_id": inst.id,
                    "symbol": inst.symbol,
                    "market": inst.market,
                    "label": record["label"],
                    "score": record.get("score"),
                    "confidence": record.get("confidence"),
                    "rule_id": record.get("rule_id"),
                    "data_origin": record.get("data_origin"),
                }
            )
        except Exception as exc:  # one bad instrument must not stop the scan
            errors.append({"instrument_id": inst.id, "error": str(exc)})
    status = "PARTIAL" if errors and results else ("FAILED" if errors else "DONE")
    summary = {
        "run_id": run_id,
        "status": status,
        "instruments": len(instruments),
        "analysed": len(results),
        "labels": labels,
        "errors": errors,
        "results": results,
    }
    db.execute(
        """
        INSERT INTO jobs (id, job_type, status, params_json, progress, result_json, started_at, finished_at)
        VALUES (?,?,?,?,?,?,?,?)
        """,
        (
            run_id,
            "SCAN",
            status,
            json.dumps({"source_run_type": source_run_type}),
            100,
            json.dumps({"labels": labels, "analysed": len(results), "errors": errors}),
            iso(utcnow()),
            iso(utcnow()),
        ),
    )
    if return_records:
        summary["records"] = records_out
    return summary


def latest_recommendations(db: Database, limit: int = 100) -> list[dict[str, Any]]:
    rows = db.query(
        """
        SELECT r.*, p.as_of, p.horizon_bars, p.horizon_label, p.context, p.band_pct, p.eval_due_at,
               i.symbol, i.name, i.market, i.currency, i.metadata_json,
               ps.status AS lifecycle_status
        FROM recommendations r
        JOIN predictions p ON p.id = r.prediction_id
        JOIN instruments i ON i.id = r.instrument_id
        JOIN prediction_status ps ON ps.prediction_id = r.prediction_id
        WHERE ps.status = 'ACTIVE' AND p.context = 'LIVE'
        ORDER BY p.created_at DESC
        LIMIT ?
        """,
        (limit,),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        meta = json.loads(r.get("metadata_json") or "{}")
        item = dict(r)
        item["score"] = item.get("composite_score")
        item["rule_id"] = item.get("matched_rule_id")
        item["reason_codes"] = json.loads(item.pop("reason_codes_json") or "[]")
        item["evidence"] = json.loads(item.pop("evidence_json") or "[]")
        item["invalidation"] = json.loads(item.pop("invalidation_json") or "{}")
        item["risk_plan"] = json.loads(item.pop("risk_plan_json") or "{}")
        item["sub_labels"] = json.loads(item.pop("sub_labels_json") or "[]")
        for k in ("module_scores_json", "weights_used_json", "confidence_parts_json"):
            v = item.pop(k, None)
            item[k.replace("_json", "")] = json.loads(v) if v else None
        item["data_origin"] = DEMO_FLAG if meta.get("demo") else None
        item["data_disclaimer"] = DEMO_DISCLAIMER if meta.get("demo") else None
        item["paper_only"] = True
        item.pop("metadata_json", None)
        out.append(item)
    return out


def prediction_detail(db: Database, prediction_id: str) -> dict[str, Any] | None:
    row = db.query_one(
        """
        SELECT r.*, p.as_of, p.horizon_bars, p.horizon_label, p.context, p.band_pct, p.eval_due_at,
               p.created_at AS prediction_created_at, p.direction_bias,
               i.symbol, i.name, i.market, i.currency, i.metadata_json, ps.status AS lifecycle_status
        FROM recommendations r
        JOIN predictions p ON p.id = r.prediction_id
        JOIN instruments i ON i.id = r.instrument_id
        LEFT JOIN prediction_status ps ON ps.prediction_id = r.prediction_id
        WHERE r.prediction_id = ?
        """,
        (prediction_id,),
    )
    if not row:
        return None
    item = dict(row)
    item["reason_codes"] = json.loads(item.pop("reason_codes_json") or "[]")
    item["evidence"] = json.loads(item.pop("evidence_json") or "[]")
    item["invalidation"] = json.loads(item.pop("invalidation_json") or "{}")
    item["risk_plan"] = json.loads(item.pop("risk_plan_json") or "{}")
    for k in ("module_scores_json", "weights_used_json", "confidence_parts_json"):
        v = item.pop(k, None)
        item[k.replace("_json", "")] = json.loads(v) if v else None
    meta = json.loads(item.pop("metadata_json", None) or "{}")
    item["data_origin"] = DEMO_FLAG if meta.get("demo") else None
    item["data_disclaimer"] = DEMO_DISCLAIMER if meta.get("demo") else None
    outcome = db.query_one("SELECT * FROM outcomes WHERE prediction_id=? ORDER BY rowid DESC LIMIT 1", (prediction_id,))
    item["outcome"] = outcome
    snapshot = db.query_one(
        "SELECT payload_sha256, prev_snapshot_sha256, snapshot_version, created_at FROM prediction_snapshots WHERE prediction_id=?",
        (prediction_id,),
    )
    item["snapshot"] = snapshot
    return item


def evaluate_predictions(db: Database, now: datetime | None = None) -> dict[str, Any]:
    """Evaluate ACTIVE predictions that have new bars. Idempotent: one FINAL outcome per prediction."""
    now = now or utcnow()
    active = db.query(
        """
        SELECT p.id, p.label, p.as_of, p.horizon_bars, p.band_pct, p.context,
               r.entry_price, r.stop_price, r.target_1, r.target_2, r.instrument_id
        FROM predictions p
        JOIN prediction_status ps ON ps.prediction_id = p.id
        JOIN recommendations r ON r.prediction_id = p.id
        WHERE ps.status IN ('ACTIVE','TRIGGERED') AND p.kind='RECOMMENDATION'
        """
    )
    scored = 0
    skipped = 0
    results: list[dict[str, Any]] = []
    for row in active:
        existing = db.query_one("SELECT id FROM outcomes WHERE prediction_id=? AND kind='FINAL'", (row["id"],))
        if existing:
            skipped += 1
            continue
        bars = load_candles(db, row["instrument_id"])
        due = parse_iso(row["as_of"]) + timedelta(days=int(row["horizon_bars"]))
        if now < due:
            skipped += 1
            continue
        prediction = {
            "label": row["label"],
            "as_of": row["as_of"],
            "horizon_bars": row["horizon_bars"],
            "band_pct": row["band_pct"],
            "entry": row["entry_price"],
            "stop": row["stop_price"],
            "target_1": row["target_1"],
            "target_2": row["target_2"],
        }
        result = ledger_core.evaluate_outcome(prediction, bars)
        outcome_id = _id("out")
        event_type = "VOIDED" if result["outcome"] == "VOID" else "SCORED"
        new_status = "VOID" if result["outcome"] == "VOID" else "SCORED"
        event_id = _id("evt")
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO outcomes (id, prediction_id, kind, outcome, status_code, return_pct, return_r,
                    mfe_r, mae_r, first_touch, horizon_end_at, details_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    outcome_id,
                    row["id"],
                    "FINAL",
                    result["outcome"],
                    result["status_code"],
                    result["return_pct"],
                    result["return_r"],
                    result["mfe_r"],
                    result["mae_r"],
                    result["first_touch"],
                    result["horizon_end_at"],
                    json.dumps({"note": result.get("note")}),
                ),
            )
            conn.execute(
                "INSERT INTO prediction_events (id, prediction_id, event_type, effective_at, details_json) VALUES (?,?,?,?,?)",
                (event_id, row["id"], event_type, iso(now), json.dumps({"outcome": result["outcome"]})),
            )
            conn.execute(
                "UPDATE prediction_status SET status=?, last_event_id=?, updated_at=? WHERE prediction_id=?",
                (new_status, event_id, iso(now), row["id"]),
            )
        scored += 1
        results.append({"prediction_id": row["id"], "outcome": result["outcome"], "status_code": result["status_code"]})
    return {"evaluated": scored, "skipped": skipped, "results": results}


def live_scoreboard(db: Database) -> dict[str, Any]:
    rows = db.query(
        """
        SELECT o.* FROM outcomes o
        JOIN predictions p ON p.id = o.prediction_id
        WHERE o.kind='FINAL' AND p.context='LIVE' AND p.kind='RECOMMENDATION'
        """
    )
    sb = ledger_core.scoreboard(rows)
    sb["scope"] = "LIVE recommendations only. Backtest and replay outcomes are excluded."
    return sb


def ledger_verify(db: Database) -> dict[str, Any]:
    """Verify snapshot hashes and the per-instrument hash chain. Reports problems; never repairs."""
    rows = db.query(
        """
        SELECT ps.prediction_id, ps.payload_json, ps.payload_sha256, ps.prev_snapshot_sha256, p.instrument_id
        FROM prediction_snapshots ps JOIN predictions p ON p.id = ps.prediction_id
        ORDER BY p.instrument_id ASC, ps.rowid ASC
        """
    )
    errors: list[dict[str, Any]] = []
    expected_prev: dict[str, str | None] = {}
    for r in rows:
        iid = r["instrument_id"]
        calc = ledger_core.payload_hash(json.loads(r["payload_json"]))
        if calc != r["payload_sha256"]:
            errors.append({"prediction_id": r["prediction_id"], "error": "PAYLOAD_HASH_MISMATCH", "instrument_id": iid})
        if r["payload_sha256"] != calc:
            errors.append({"prediction_id": r["prediction_id"], "error": "STORED_HASH_MISMATCH", "instrument_id": iid})
        if iid in expected_prev and r["prev_snapshot_sha256"] != expected_prev[iid]:
            errors.append({"prediction_id": r["prediction_id"], "error": "CHAIN_BROKEN", "instrument_id": iid})
        expected_prev[iid] = r["payload_sha256"]
    return {"ok": not errors, "checked": len(rows), "errors": errors}
