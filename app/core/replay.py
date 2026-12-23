"""Historical replay evaluation (pure).

A forecast at bar i is scored only with bars after i. Target is checked before
the stop on the same bar? No: the conservative rule is stop first, same as the ledger.
Version: replay-1.0.0
"""

from __future__ import annotations

from typing import Any, Sequence

from .models import Candle

REPLAY_VERSION = "replay-1.0.0"


def forecast_levels(entry: float, atr: float, direction: str, *, atr_stop: float = 2.0, reward_ratio: float = 2.0) -> dict[str, float]:
    """Simple ATR plan: stop at 2 ATR, target at 4 ATR (2R) for a bullish plan; mirrored for bearish."""
    risk = atr * atr_stop
    reward = risk * reward_ratio
    if direction == "BEARISH":
        return {"entry": entry, "stop": entry + risk, "target": max(0.0001, entry - reward)}
    return {"entry": entry, "stop": max(0.0001, entry - risk), "target": entry + reward}


def evaluate_forecast(
    *,
    entry: float,
    stop: float,
    target: float,
    direction: str,
    horizon_bars: int,
    future_bars: Sequence[Candle],
    cost_pct: float,
    band_pct: float = 1.0,
) -> dict[str, Any]:
    """Score one directional forecast against the next `horizon_bars` bars.

    direction: BULLISH (long), BEARISH (short idea, scored on price fall) or NEUTRAL.
    net_return_pct subtracts the round-trip cost estimate. MFE/MAE are in percent
    of entry price and are measured in the forecast direction.
    """
    window = list(future_bars[:horizon_bars])
    if not window or entry <= 0:
        return {
            "actual_outcome": "NEUTRAL",
            "exit_reason": "HORIZON_ENDED",
            "actual_return_pct": None,
            "net_return_pct": None,
            "mfe_pct": None,
            "mae_pct": None,
            "bars_used": 0,
        }
    highs = [float(b.high) for b in window]
    lows = [float(b.low) for b in window]
    last = float(window[-1].close)
    falling = direction == "BEARISH"
    if direction == "NEUTRAL":
        ret = (last - entry) / entry * 100.0
        return {
            "actual_outcome": "NEUTRAL",
            "exit_reason": "HORIZON_ENDED",
            "actual_return_pct": round(ret, 4),
            "net_return_pct": round(ret - cost_pct, 4),
            "mfe_pct": round((max(highs) - entry) / entry * 100.0, 4),
            "mae_pct": round((min(lows) - entry) / entry * 100.0, 4),
            "bars_used": len(window),
        }
    if falling:
        best = (entry - min(lows)) / entry * 100.0
        worst = (entry - max(highs)) / entry * 100.0
    else:
        best = (max(highs) - entry) / entry * 100.0
        worst = (min(lows) - entry) / entry * 100.0
    exit_reason = "HORIZON_ENDED"
    exit_price = last
    for b in window:
        hi, lo = float(b.high), float(b.low)
        if falling:
            stop_hit = hi >= stop
            target_hit = lo <= target
        else:
            stop_hit = lo <= stop
            target_hit = hi >= target
        # Stop is checked first on the same bar (conservative).
        if stop_hit:
            exit_reason = "STOP_HIT"
            exit_price = stop
            break
        if target_hit:
            exit_reason = "TARGET_HIT"
            exit_price = target
            break
    raw = (entry - exit_price) / entry * 100.0 if falling else (exit_price - entry) / entry * 100.0
    net = raw - cost_pct
    if exit_reason == "TARGET_HIT":
        outcome = "WIN"
    elif exit_reason == "STOP_HIT":
        outcome = "LOSS"
    else:
        outcome = "WIN" if raw >= band_pct else ("LOSS" if raw <= -band_pct else "NEUTRAL")
    return {
        "actual_outcome": outcome,
        "exit_reason": exit_reason,
        "actual_return_pct": round(raw, 4),
        "net_return_pct": round(net, 4),
        "mfe_pct": round(best, 4),
        "mae_pct": round(worst, 4),
        "bars_used": len(window),
    }


def replay_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate replay outcomes."""
    n = len(rows)
    wins = sum(1 for r in rows if r.get("actual_outcome") == "WIN")
    losses = sum(1 for r in rows if r.get("actual_outcome") == "LOSS")
    neutral = sum(1 for r in rows if r.get("actual_outcome") == "NEUTRAL")
    directional = [r for r in rows if r.get("direction_bias") in ("BULLISH", "BEARISH")]
    correct = 0
    for r in directional:
        ret = r.get("actual_return_pct")
        if ret is None:
            continue
        correct += 1 if (ret > 0 if r["direction_bias"] == "BULLISH" else ret < 0) else 0
    nets = sorted(float(r["net_return_pct"]) for r in rows if r.get("net_return_pct") is not None)
    mfes = [float(r["mfe_pct"]) for r in rows if r.get("mfe_pct") is not None]
    maes = [float(r["mae_pct"]) for r in rows if r.get("mae_pct") is not None]
    median_net = None
    if nets:
        mid = len(nets) // 2
        median_net = nets[mid] if len(nets) % 2 else (nets[mid - 1] + nets[mid]) / 2.0
    scored = wins + losses
    return {
        "version": REPLAY_VERSION,
        "rows": n,
        "wins": wins,
        "losses": losses,
        "neutral": neutral,
        "hit_rate_pct": round(wins / scored * 100.0, 2) if scored else None,
        "direction_accuracy_pct": round(correct / len(directional) * 100.0, 2) if directional else None,
        "avg_net_return_pct": round(sum(nets) / len(nets), 4) if nets else None,
        "median_net_return_pct": round(median_net, 4) if median_net is not None else None,
        "positive_net_rate_pct": round(sum(1 for v in nets if v > 0) / len(nets) * 100.0, 2) if nets else None,
        "avg_mfe_pct": round(sum(mfes) / len(mfes), 4) if mfes else None,
        "avg_mae_pct": round(sum(maes) / len(maes), 4) if maes else None,
        "note": "Each row is one independent signal. Rows overlap in time, so no portfolio equity curve is shown. Replay uses only data that existed at each past date. Simulated results do not predict future results.",
    }
