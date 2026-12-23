"""AI intelligence service: model forecasts, market context, news tone, and enhanced analysis."""

from __future__ import annotations

import bisect
import uuid
from typing import Any

from ..core import features, ml
from ..core import sentiment as sentiment_core
from ..core.analysis import analyse_candles, technical_score
from ..core.models import iso
from . import model_service, scan_service

FORECAST_HORIZONS = (1, 5, 20)


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def _benchmark_row(db: Any, instrument: Any) -> dict[str, Any] | None:
    bench = model_service.find_benchmark(db, instrument.market)
    if not bench:
        return None
    return {"id": bench.id, "name": bench.name, "symbol": bench.symbol}


def _close_on_or_before(days: list[str], closes: list[float], target_day: str) -> float | None:
    idx = bisect.bisect_right(days, target_day) - 1
    if idx < 0:
        return None
    return closes[idx]


def _relative_strength(candles: list[Any], bench_candles: list[Any], bars: int = 20) -> float | None:
    if len(candles) < bars + 1 or len(bench_candles) < bars + 1:
        return None
    try:
        c0, c1 = float(candles[-1 - bars].close), float(candles[-1].close)
        days = [c.open_time.strftime("%Y-%m-%d") for c in bench_candles]
        closes = [float(c.close) for c in bench_candles]
        d0 = candles[-1 - bars].open_time.strftime("%Y-%m-%d")
        d1 = candles[-1].open_time.strftime("%Y-%m-%d")
        b0 = _close_on_or_before(days, closes, d0)
        b1 = _close_on_or_before(days, closes, d1)
        if not c0 or not b0 or not b1:
            return None
        return (c1 / c0 - 1.0) - (b1 / b0 - 1.0)
    except (IndexError, ValueError, ZeroDivisionError):
        return None


def market_context(instrument: Any, candles: list[Any], bench_candles: list[Any], bench: dict[str, Any] | None) -> dict[str, Any] | None:
    """Trend of the benchmark plus the asset's relative strength over 20 sessions."""
    if not bench or not bench_candles or len(bench_candles) < 60:
        return None
    as_of_day = candles[-1].open_time.strftime("%Y-%m-%d") if candles else None
    trimmed = [c for c in bench_candles if not as_of_day or c.open_time.strftime("%Y-%m-%d") <= as_of_day]
    if len(trimmed) < 60:
        return None
    tech = technical_score(trimmed, "CRYPTO" if instrument.market == "CRYPTO" else "IN_STOCK")
    bench_score = float(tech["score"]) if tech.get("status") == "OK" and tech.get("score") is not None else None
    is_bench = instrument.id == bench["id"]
    rel = None if is_bench else _relative_strength(candles, trimmed)
    if bench_score is None and rel is None:
        return None
    rel_score = max(-100.0, min(100.0, (rel or 0.0) * 500.0))
    base = bench_score if bench_score is not None else 0.0
    score = round(max(-100.0, min(100.0, 0.5 * base + 0.5 * rel_score)), 2)
    if is_bench:
        note = f"This is the benchmark itself. Its trend score is {base:+.0f} out of 100."
    else:
        note = (
            f"{bench['name']} trend score is {base:+.0f}. "
            f"This asset moved {((rel or 0.0) * 100):+.1f}% against it over 20 sessions."
        )
    return {
        "score": score,
        "benchmark_symbol": bench["symbol"],
        "benchmark_name": bench["name"],
        "benchmark_score": round(base, 2),
        "relative_strength_20d_pct": round((rel or 0.0) * 100.0, 2) if rel is not None else None,
        "note": note,
    }


def _news_context(db: Any, instrument_id: str) -> dict[str, Any] | None:
    rows = db.query("SELECT sentiment_score, sentiment_label FROM news_items WHERE instrument_id=? ORDER BY rowid DESC LIMIT 20", (instrument_id,))
    if not rows:
        return None
    return sentiment_core.aggregate(rows)


def build_ai_context(db: Any, instrument: Any, candles: list[Any], *, bench_candles: list[Any] | None = None, bench: dict[str, Any] | None = None) -> dict[str, Any]:
    if bench is None:
        bench = _benchmark_row(db, instrument)
    if bench_candles is None:
        bench_candles = scan_service.load_candles(db, bench["id"]) if bench else []
    is_bench = bool(bench and instrument.id == bench["id"])
    frows = features.feature_rows(candles, bench_candles, is_benchmark=is_bench)
    feat = frows[-1] if frows else None
    ctx: dict[str, Any] = {"ml": None, "forecasts": [], "market_context": None, "news": None}
    ctx["market_context"] = market_context(instrument, candles, bench_candles, bench)
    ctx["news"] = _news_context(db, instrument.id)
    if feat:
        for h in FORECAST_HORIZONS:
            artifact, row, promoted = model_service.load_forecast_artifact(db, instrument.market, h)
            if not artifact or not row:
                continue
            try:
                prob = ml.predict_up_probability(artifact, feat["x"])
            except Exception:
                continue
            expected = ml.expected_return_pct(artifact, prob)
            score = ml.probability_to_score(prob)
            test_metrics = (row.get("metrics") or {}).get("test") or {}
            cal_err = test_metrics.get("calibration_error")
            calibrated = cal_err is not None and float(cal_err) <= 0.08 and int(test_metrics.get("rows") or 0) >= 100
            direction = "BULLISH" if prob >= 0.55 else ("BEARISH" if prob <= 0.45 else "NEUTRAL")
            forecast = {
                "horizon_bars": h,
                "horizon_label": f"{h} session" + ("" if h == 1 else "s"),
                "up_probability": round(prob, 4),
                "expected_return_pct": expected,
                "score": score,
                "direction_bias": direction,
                "model_version": row["version"],
                "model_version_id": row["id"],
                "algorithm": row["algorithm"],
                "calibrated": calibrated,
                "calibration_error": cal_err,
                "threshold": (row.get("params") or {}).get("threshold"),
                "promoted": promoted,
                "model_status": row.get("status"),
            }
            ctx["forecasts"].append(forecast)
            if promoted and (h == 5 or ctx["ml"] is None):
                if h == 5 or not ctx["ml"]:
                    ctx["ml"] = {
                        "horizon_bars": h,
                        "up_probability": round(prob, 4),
                        "expected_return_pct": expected,
                        "score": score,
                        "model_version": row["version"],
                        "model_version_id": row["id"],
                        "algorithm": row["algorithm"],
                        "calibrated": calibrated,
                        "calibration_error": cal_err,
                        "threshold": (row.get("params") or {}).get("threshold"),
                        "promoted": True,
                    }
    return ctx


def _save_model_predictions(db: Any, instrument: Any, ai_ctx: dict[str, Any], candles: list[Any]) -> int:
    if not candles:
        return 0
    as_of = iso(candles[-1].open_time)
    written = 0
    band = "2.0" if instrument.market == "CRYPTO" else "1.0"
    for f in ai_ctx.get("forecasts") or []:
        try:
            cur = db.execute(
                "INSERT OR IGNORE INTO model_predictions (id, model_version_id, instrument_id, as_of, horizon_bars, up_probability, expected_return_pct, score, band_pct, direction_bias) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    _id("mpred"),
                    f["model_version_id"],
                    instrument.id,
                    as_of,
                    f["horizon_bars"],
                    str(f["up_probability"]),
                    str(f["expected_return_pct"]),
                    str(f["score"]),
                    band,
                    f["direction_bias"],
                ),
            )
            written += cur.rowcount
        except Exception:
            continue
    return written


def analyse_instrument(
    db: Any,
    instrument: Any,
    settings: dict[str, Any],
    *,
    as_of: str | None = None,
    held: bool = False,
    held_state: dict[str, Any] | None = None,
    live: bool = True,
) -> dict[str, Any]:
    """Run the shared analysis with AI context (models, market context, news tone) when available."""
    candles = scan_service.load_candles(db, instrument.id, end_time=as_of)
    ai_ctx: dict[str, Any] | None = None
    if candles and not (instrument.metadata or {}).get("demo"):
        try:
            ai_ctx = build_ai_context(db, instrument, candles)
        except Exception:
            ai_ctx = None
        if ai_ctx and not (ai_ctx.get("ml") or ai_ctx.get("market_context") or (ai_ctx.get("news") or {}).get("count")):
            ai_ctx = None
    record = analyse_candles(
        instrument,
        candles,
        settings,
        as_of=as_of or (iso(candles[-1].open_time) if candles else None),
        held=held,
        held_state=held_state,
        ai_context=ai_ctx,
    )
    if ai_ctx:
        record["ai"] = ai_ctx
        if live and record.get("data_status") == "OK":
            _save_model_predictions(db, instrument, ai_ctx, candles)
    return record


def asset_insight(db: Any, instrument: Any, settings: dict[str, Any], *, held: bool = False) -> dict[str, Any]:
    """Compact AI view for an asset page or portfolio row (not saved as a recommendation)."""
    record = analyse_instrument(db, instrument, settings, held=held, live=False)
    return {
        "label": record.get("label"),
        "rule_id": record.get("rule_id"),
        "reasons": record.get("reasons"),
        "score": record.get("score"),
        "confidence": record.get("confidence"),
        "coverage": record.get("coverage"),
        "entry": record.get("entry"),
        "stop": record.get("stop"),
        "target_1": record.get("target_1"),
        "target_2": record.get("target_2"),
        "rr_primary": record.get("rr_primary"),
        "atr": record.get("atr"),
        "setup": record.get("setup"),
        "invalidation": record.get("invalidation"),
        "explanation_text": (record.get("explanation") or {}).get("text"),
        "ai": record.get("ai"),
        "data_status": record.get("data_status"),
    }
