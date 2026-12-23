"""Pure feature builder for model training and live prediction.

Every feature at bar i uses candles[0..i] only. Labels look forward and are used
only for training and evaluation.
Version: features-1.0.0
"""

from __future__ import annotations

from typing import Any, Sequence

from . import indicators as ind
from .models import Candle

FEATURES_VERSION = "features-1.0.0"
WARMUP = 200

FEATURE_NAMES = [
    "ret_1",
    "ret_5",
    "ret_10",
    "ret_20",
    "vol_20",
    "rsi_scaled",
    "macd_hist_norm",
    "sma20_dist",
    "sma50_dist",
    "sma200_dist",
    "vol_z",
    "atr_pct",
    "range_pos_20",
    "rel_ret_20",
]


def _benchmark_returns(benchmark: Sequence[Candle] | None) -> tuple[dict[str, float], dict[str, float]]:
    """Map date (YYYY-MM-DD) -> 20-bar return and previous-close, from benchmark candles."""
    out20: dict[str, float] = {}
    if not benchmark:
        return out20, {}
    dates = [c.open_time.strftime("%Y-%m-%d") for c in benchmark]
    closes = [float(c.close) for c in benchmark]
    for i, day in enumerate(dates):
        if i >= 20 and closes[i - 20] > 0:
            out20[day] = closes[i] / closes[i - 20] - 1.0
    return out20, dict(zip(dates, closes))


def feature_rows(
    candles: Sequence[Candle],
    benchmark: Sequence[Candle] | None = None,
    *,
    is_benchmark: bool = False,
) -> list[dict[str, Any]]:
    """Return one feature row per usable candle, in order.

    Each row: {"i": index, "date": "YYYY-MM-DD", "open_time": iso, "close": float, "x": [floats]}.
    """
    n = len(candles)
    if n <= WARMUP:
        return []
    closes = [float(c.close) for c in candles]
    volumes = [float(c.volume) for c in candles]
    sma20 = ind.sma_series(closes, 20)
    sma50 = ind.sma_series(closes, 50)
    sma200 = ind.sma_series(closes, 200)
    rsi = ind.rsi_series(closes, 14)
    atr = ind.atr_series(candles, 14)
    macd = ind.macd_series(closes)["hist"]
    volz = ind.volume_zscore_series(candles, 20)
    bench20, _ = _benchmark_returns(benchmark)
    rows: list[dict[str, Any]] = []
    returns: list[float | None] = [None] * n
    for i in range(1, n):
        if closes[i - 1] > 0:
            returns[i] = closes[i] / closes[i - 1] - 1.0
    for i in range(WARMUP, n):
        c = closes[i]
        if c <= 0:
            continue
        window_rets = [r for r in returns[i - 19 : i + 1] if r is not None]
        if len(window_rets) < 20 or rsi[i] is None or atr[i] is None or macd[i] is None:
            continue
        mean = sum(window_rets) / len(window_rets)
        var = sum((r - mean) ** 2 for r in window_rets) / len(window_rets)
        vol20 = var ** 0.5
        sum_vol = 0.0
        for k in range(i - 19, i + 1):
            sum_vol += volumes[k]
        if sum_vol <= 0:
            continue
        low20 = min(float(x.low) for x in candles[i - 19 : i + 1])
        high20 = max(float(x.high) for x in candles[i - 19 : i + 1])
        day = candles[i].open_time.strftime("%Y-%m-%d")
        ret20 = c / closes[i - 20] - 1.0 if closes[i - 20] > 0 else 0.0
        rel20 = 0.0 if is_benchmark else (ret20 - bench20.get(day, ret20))
        x = [
            returns[i] if returns[i] is not None else 0.0,
            c / closes[i - 5] - 1.0 if closes[i - 5] > 0 else 0.0,
            c / closes[i - 10] - 1.0 if closes[i - 10] > 0 else 0.0,
            ret20,
            vol20,
            (rsi[i] - 50.0) / 50.0,
            macd[i] / c,
            c / sma20[i] - 1.0 if sma20[i] else 0.0,
            c / sma50[i] - 1.0 if sma50[i] else 0.0,
            c / sma200[i] - 1.0 if sma200[i] else 0.0,
            max(-4.0, min(4.0, volz[i] if volz[i] is not None else 0.0)),
            (atr[i] / c) if atr[i] is not None else 0.0,
            (c - low20) / (high20 - low20) if high20 > low20 else 0.5,
            rel20,
        ]
        rows.append(
            {
                "i": i,
                "date": day,
                "open_time": candles[i].open_time.isoformat(),
                "close": c,
                "x": [round(float(v), 8) for v in x],
            }
        )
    return rows


def label_rows(candles: Sequence[Candle], rows: list[dict[str, Any]], horizon: int) -> list[dict[str, Any]]:
    """Attach forward label and forward return over `horizon` bars. Drops rows without a full future."""
    n = len(candles)
    out: list[dict[str, Any]] = []
    for row in rows:
        i = row["i"]
        j = i + horizon
        if j >= n:
            continue
        base = float(candles[i].close)
        future = float(candles[j].close)
        if base <= 0:
            continue
        fwd = future / base - 1.0
        item = dict(row)
        item["y"] = 1 if fwd > 0 else 0
        item["fwd_ret"] = fwd
        out.append(item)
    return out


def latest_features(
    candles: Sequence[Candle],
    benchmark: Sequence[Candle] | None = None,
    *,
    is_benchmark: bool = False,
) -> dict[str, Any] | None:
    rows = feature_rows(candles, benchmark, is_benchmark=is_benchmark)
    return rows[-1] if rows else None
