"""Prediction outcome evaluation and scoreboards (pure).

Version: ledger-1.0.0
"""

from __future__ import annotations

import hashlib
import json
import math
from decimal import Decimal
from typing import Any, Sequence

from .models import Candle, iso, parse_iso
from .money import D

LEDGER_VERSION = "ledger-1.0.0"
MIN_SCORED_OUTCOMES_WARNING = 30


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def payload_hash(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _r(value: Any) -> str | None:
    if value is None:
        return None
    return str(Decimal(str(round(float(value), 4))))


def evaluate_outcome(prediction: dict[str, Any], bars: Sequence[Candle]) -> dict[str, Any]:
    """Evaluate one saved prediction against the price path after its as_of time.

    First-touch rules: stop is checked before a target on the same bar.
    Missing bars give VOID. Neutral labels never become WIN or LOSS.
    """
    label = prediction.get("label")
    as_of = prediction.get("as_of")
    horizon = int(prediction.get("horizon_bars") or 0)
    band = D(str(prediction.get("band_pct", "1.0")))
    entry = D(str(prediction["entry"])) if prediction.get("entry") is not None else None
    after = [b for b in bars if as_of is None or b.open_time > parse_iso(as_of)]
    window = after[:horizon] if horizon > 0 else []
    if entry is None or entry <= 0 or not window:
        return {
            "outcome": "VOID",
            "status_code": "VOID_DATA",
            "return_pct": None,
            "return_r": None,
            "mfe_r": None,
            "mae_r": None,
            "first_touch": None,
            "horizon_end_at": None,
            "data_delay_bars": None,
            "note": "No price bars were available after the prediction time.",
        }

    stop = D(str(prediction["stop"])) if prediction.get("stop") is not None else None
    t1 = D(str(prediction["target_1"])) if prediction.get("target_1") is not None else None
    t2 = D(str(prediction["target_2"])) if prediction.get("target_2") is not None else None
    r_unit = (entry - stop) if (stop is not None and stop < entry) else None
    bar_moves = [(float(b.high - entry), float(entry - b.low)) for b in window]
    mfe_r = max((m / float(r_unit) for m, _ in bar_moves), default=None) if r_unit else None
    mae_r = max((m / float(r_unit) for _, m in bar_moves), default=None) if r_unit else None
    horizon_end_at = iso(window[-1].open_time)

    if label in ("HOLD", "NO TRADE", "IGNORE") or label in ("DATA_STALE", "INSUFFICIENT_DATA", "DATA_UNAVAILABLE"):
        last = window[-1]
        ret = (float(last.close) - float(entry)) / float(entry) * 100.0
        return {
            "outcome": "NEUTRAL",
            "status_code": "HORIZON_ENDED",
            "return_pct": _r(ret),
            "return_r": None,
            "mfe_r": _r(mfe_r),
            "mae_r": _r(mae_r),
            "first_touch": "NONE",
            "horizon_end_at": horizon_end_at,
            "data_delay_bars": None,
            "note": "Neutral label. No directional bet is scored as a win or a loss.",
        }

    if label in ("SELL", "PARTIAL SELL"):
        last = window[-1]
        ret = (float(last.close) - float(entry)) / float(entry) * 100.0
        if ret <= -float(band):
            outcome = "WIN"
        elif ret >= float(band):
            outcome = "LOSS"
        else:
            outcome = "NEUTRAL"
        return {
            "outcome": outcome,
            "status_code": "HORIZON_ENDED",
            "return_pct": _r(ret),
            "return_r": None,
            "mfe_r": _r(mfe_r),
            "mae_r": _r(mae_r),
            "first_touch": "NONE",
            "horizon_end_at": horizon_end_at,
            "data_delay_bars": None,
            "note": "Bearish label. A fall larger than the deadband is a win.",
        }

    # Bullish labels: BUY, BUY MORE, WATCHLIST.
    if stop is not None and t1 is not None and t2 is not None and r_unit is not None and r_unit > 0:
        t1_hit = False
        for bar in window:
            working_stop = entry if t1_hit else stop
            stop_touched = bar.low <= working_stop
            t1_touched = bar.high >= t1
            # Same-bar rule: stop is treated as hit first.
            if stop_touched:
                if t1_hit:
                    ret = (float(entry) - float(entry)) / float(entry) * 100.0
                    return_r = 0.75  # half at T1 (+1.5R) and half at breakeven
                    return {
                        "outcome": "WIN",
                        "status_code": "T1_HIT",
                        "return_pct": _r((float(t1) - float(entry)) / float(entry) * 50.0),
                        "return_r": str(return_r),
                        "mfe_r": _r(mfe_r),
                        "mae_r": _r(mae_r),
                        "first_touch": "T1",
                        "horizon_end_at": horizon_end_at,
                        "data_delay_bars": None,
                        "note": "T1 touched first. Half sold at T1 and the rest closed at breakeven.",
                    }
                ret = (float(stop) - float(entry)) / float(entry) * 100.0
                return {
                    "outcome": "LOSS",
                    "status_code": "STOPPED",
                    "return_pct": _r(ret),
                    "return_r": "-1",
                    "mfe_r": _r(mfe_r),
                    "mae_r": _r(mae_r),
                    "first_touch": "STOP",
                    "horizon_end_at": horizon_end_at,
                    "data_delay_bars": None,
                    "note": "Stop was hit. A same-bar target touch counts as a stop first.",
                }
            if not t1_hit and t1_touched:
                t1_hit = True
            if bar.high >= t2:
                ret = (float(t2) - float(entry)) / float(entry) * 100.0
                rr = (float(t2) - float(entry)) / float(r_unit)
                return {
                    "outcome": "WIN",
                    "status_code": "T2_HIT",
                    "return_pct": _r(ret),
                    "return_r": _r(rr),
                    "mfe_r": _r(mfe_r),
                    "mae_r": _r(mae_r),
                    "first_touch": "T1" if t1_hit and bar.high < t2 else "T2",
                    "horizon_end_at": horizon_end_at,
                    "data_delay_bars": None,
                    "note": "Second target was reached before the stop.",
                }
        last = window[-1]
        ret = (float(last.close) - float(entry)) / float(entry) * 100.0
        r_val = (float(last.close) - float(entry)) / float(r_unit)
        if t1_hit:
            return {
                "outcome": "WIN",
                "status_code": "T1_HIT",
                "return_pct": _r(ret),
                "return_r": _r(max(r_val, 0.75)),
                "mfe_r": _r(mfe_r),
                "mae_r": _r(mae_r),
                "first_touch": "T1",
                "horizon_end_at": horizon_end_at,
                "data_delay_bars": None,
                "note": "First target was reached before the stop.",
            }
        if ret >= float(band):
            outcome = "WIN"
        elif ret <= -float(band):
            outcome = "LOSS"
        else:
            outcome = "NEUTRAL"
        return {
            "outcome": outcome,
            "status_code": "HORIZON_ENDED",
            "return_pct": _r(ret),
            "return_r": _r(r_val),
            "mfe_r": _r(mfe_r),
            "mae_r": _r(mae_r),
            "first_touch": "NONE",
            "horizon_end_at": horizon_end_at,
            "data_delay_bars": None,
            "note": "Horizon ended before a target or stop was touched. The stored deadband decides the result.",
        }

    # Bullish label without a full risk plan (for example capped WATCHLIST).
    last = window[-1]
    ret = (float(last.close) - float(entry)) / float(entry) * 100.0
    if ret >= float(band):
        outcome = "WIN"
    elif ret <= -float(band):
        outcome = "LOSS"
    else:
        outcome = "NEUTRAL"
    return {
        "outcome": outcome,
        "status_code": "HORIZON_ENDED",
        "return_pct": _r(ret),
        "return_r": None,
        "mfe_r": _r(mfe_r),
        "mae_r": _r(mae_r),
        "first_touch": "NONE",
        "horizon_end_at": horizon_end_at,
        "data_delay_bars": None,
        "note": "Horizon ended. The stored deadband decides the result.",
    }


def wilson_interval(hits: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    if total <= 0:
        return None
    p = hits / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def scoreboard(outcomes: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate final outcomes. NEUTRAL and VOID are excluded from hit rate."""
    wins = sum(1 for o in outcomes if o.get("outcome") == "WIN")
    losses = sum(1 for o in outcomes if o.get("outcome") == "LOSS")
    neutral = sum(1 for o in outcomes if o.get("outcome") == "NEUTRAL")
    void = sum(1 for o in outcomes if o.get("outcome") == "VOID")
    scored = wins + losses
    hit_rate = wins / scored if scored > 0 else None
    interval = wilson_interval(wins, scored) if scored > 0 else None
    r_values = [float(o["return_r"]) for o in outcomes if o.get("outcome") in ("WIN", "LOSS") and o.get("return_r") is not None]
    return {
        "version": LEDGER_VERSION,
        "total_outcomes": len(outcomes),
        "wins": wins,
        "losses": losses,
        "neutral": neutral,
        "void": void,
        "scored": scored,
        "hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
        "hit_rate_pct": round(hit_rate * 100, 2) if hit_rate is not None else None,
        "wilson_low_pct": round(interval[0] * 100, 2) if interval else None,
        "wilson_high_pct": round(interval[1] * 100, 2) if interval else None,
        "avg_return_r": round(sum(r_values) / len(r_values), 4) if r_values else None,
        "sample_warning": scored < MIN_SCORED_OUTCOMES_WARNING,
        "sample_warning_text": (
            f"Only {scored} scored outcomes. Fewer than {MIN_SCORED_OUTCOMES_WARNING} is too small to judge reliability."
            if scored < MIN_SCORED_OUTCOMES_WARNING
            else None
        ),
        "probability_shown": False,
        "note": "Hit rate counts WIN and LOSS only. NEUTRAL and VOID are excluded. Past outcomes do not predict future results.",
    }
