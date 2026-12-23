"""Historical replay: save past-date forecasts and score them against later prices.

Rules:
- A forecast at bar i uses features from candles[0..i] and a model trained on data ending before bar i.
- Outcomes use bars i+1 .. i+horizon only. Stop is checked before target on the same bar.
- Saved replay rows are append-only.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable

from ..core import features, indicators, ml, replay
from ..core.models import iso, utcnow
from . import model_service, scan_service

DEFAULT_START = "2025-01-01"


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def run_replay(
    db: Any,
    settings: dict[str, Any] | None = None,
    *,
    start_date: str = DEFAULT_START,
    end_date: str | None = None,
    step_bars: int = 5,
    markets: tuple[str, ...] = ("IN_STOCK", "CRYPTO"),
    horizons: tuple[int, ...] = (5,),
    limit_instruments: int | None = None,
    progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    run_id = _id("replay")
    started = iso(utcnow())
    end_date = end_date or utcnow().strftime("%Y-%m-%d")
    params = {
        "start_date": start_date,
        "end_date": end_date,
        "step_bars": step_bars,
        "markets": list(markets),
        "horizons": list(horizons),
    }
    db.execute(
        "INSERT INTO replay_runs (id, params_json, status, created_at) VALUES (?,?,?,?)",
        (run_id, json.dumps(params), "RUNNING", started),
    )
    errors: list[str] = []
    models_used: dict[str, Any] = {}
    rows_out: list[dict[str, Any]] = []
    insert_rows: list[tuple[Any, ...]] = []
    now = iso(utcnow())

    for market in markets:
        bench = model_service.find_benchmark(db, market)
        bench_candles = scan_service.load_candles(db, bench.id) if bench else []
        universe = model_service.training_universe(db, market)
        if limit_instruments:
            universe = universe[:limit_instruments]
        for horizon in horizons:
            artifact, mrow, promoted = model_service.load_forecast_artifact(db, market, horizon)
            if not artifact or not mrow:
                errors.append(f"No trained model for {market} horizon {horizon}. Skipped.")
                continue
            models_used[f"{market}:h{horizon}"] = {
                "model_version_id": mrow["id"],
                "version": mrow["version"],
                "algorithm": mrow["algorithm"],
                "promoted": promoted,
            }
            trained_end = str(artifact.get("trained_end") or ml.TRAIN_END)
            cost_pct = ml.ROUND_TRIP_COST_PCT.get(market, 0.30)
            for inst in universe:
                candles = scan_service.load_candles(db, inst.id)
                if len(candles) < features.WARMUP + horizon + 5:
                    continue
                is_bench = bool(bench and inst.id == bench.id)
                rows = features.feature_rows(candles, bench_candles, is_benchmark=is_bench)
                if not rows:
                    continue
                candidates = [
                    k
                    for k, row in enumerate(rows)
                    if start_date <= row["date"] <= end_date
                    and row["date"] > trained_end
                    and row["i"] + horizon < len(candles)
                ]
                candidates = candidates[:: max(1, step_bars)]
                if not candidates:
                    continue
                probs = ml.probabilities(artifact, [rows[k]["x"] for k in candidates])
                atr_values = indicators.atr_series(candles, 14)
                for k, prob in zip(candidates, probs):
                    row = rows[k]
                    i = row["i"]
                    atr = atr_values[i]
                    if not atr or atr <= 0:
                        continue
                    entry = float(row["close"])
                    direction = "BULLISH" if prob >= 0.55 else ("BEARISH" if prob <= 0.45 else "NEUTRAL")
                    levels = replay.forecast_levels(entry, float(atr), direction)
                    ev = replay.evaluate_forecast(
                        entry=entry,
                        stop=levels["stop"],
                        target=levels["target"],
                        direction=direction,
                        horizon_bars=horizon,
                        future_bars=candles[i + 1 : i + 1 + horizon],
                        cost_pct=cost_pct,
                        band_pct=1.0,
                    )
                    confidence = round(abs(prob - 0.5) * 200.0, 2)
                    expected = ml.expected_return_pct(artifact, prob)
                    pid = _id("rpred")
                    details = {"expected_return_pct": expected, "atr": round(float(atr), 4), "prob_up": round(prob, 4)}
                    insert_rows.append(
                        (
                            pid,
                            run_id,
                            mrow["id"],
                            inst.id,
                            inst.symbol,
                            market,
                            row["open_time"],
                            horizon,
                            direction,
                            str(round(prob, 4)),
                            str(confidence),
                            str(round(entry, 6)),
                            str(round(levels["stop"], 6)),
                            str(round(levels["target"], 6)),
                            ev["actual_outcome"],
                            ev["exit_reason"],
                            None if ev["actual_return_pct"] is None else str(ev["actual_return_pct"]),
                            None if ev["net_return_pct"] is None else str(ev["net_return_pct"]),
                            None if ev["mfe_pct"] is None else str(ev["mfe_pct"]),
                            None if ev["mae_pct"] is None else str(ev["mae_pct"]),
                            json.dumps(details),
                            now,
                        )
                    )
                    rows_out.append(
                        {
                            "direction_bias": direction,
                            "actual_outcome": ev["actual_outcome"],
                            "actual_return_pct": ev["actual_return_pct"],
                            "net_return_pct": ev["net_return_pct"],
                            "mfe_pct": ev["mfe_pct"],
                            "mae_pct": ev["mae_pct"],
                        }
                    )
                if progress is not None:
                    progress({"market": market, "horizon": horizon, "instrument": inst.symbol, "rows": len(rows_out)})

    if insert_rows:
        with db.transaction() as conn:
            conn.executemany(
                """
                INSERT INTO replay_predictions (id, run_id, model_version_id, instrument_id, symbol, market, as_of, horizon_bars,
                    direction_bias, up_probability, confidence, entry, stop, target, actual_outcome, exit_reason,
                    actual_return_pct, net_return_pct, mfe_pct, mae_pct, details_json, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                insert_rows,
            )
    summary = replay.replay_summary(rows_out)
    summary["run_id"] = run_id
    summary["params"] = params
    summary["models_used"] = models_used
    summary["errors"] = errors
    status = "FAILED" if not rows_out and errors else ("PARTIAL" if errors else "DONE")
    db.execute(
        "UPDATE replay_runs SET status=?, summary_json=?, finished_at=? WHERE id=?",
        (status, json.dumps(summary), iso(utcnow()), run_id),
    )
    return {"run_id": run_id, "status": status, "summary": summary}


def list_runs(db: Any, limit: int = 20) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM replay_runs ORDER BY rowid DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        item = dict(r)
        item["params"] = json.loads(item.pop("params_json") or "{}")
        raw = item.pop("summary_json")
        item["summary"] = json.loads(raw) if raw else None
        out.append(item)
    return out


def run_predictions(
    db: Any,
    *,
    run_id: str | None = None,
    instrument_id: str | None = None,
    horizon_bars: int | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM replay_predictions WHERE 1=1"
    params: list[Any] = []
    if run_id:
        sql += " AND run_id=?"
        params.append(run_id)
    if instrument_id:
        sql += " AND instrument_id=?"
        params.append(instrument_id)
    if horizon_bars:
        sql += " AND horizon_bars=?"
        params.append(horizon_bars)
    sql += " ORDER BY rowid DESC LIMIT ?"
    params.append(limit)
    rows = db.query(sql, params)
    for r in rows:
        if r.get("details_json"):
            r["details"] = json.loads(r.pop("details_json"))
        else:
            r.pop("details_json", None)
    return rows


def latest_summary(db: Any) -> dict[str, Any] | None:
    runs = list_runs(db, limit=1)
    return runs[0]["summary"] if runs else None
