"""Pure technical indicators on closed candles (formula version 1.0.0).

Indicators use float math for ratios; money values are converted to Decimal
only after rounding for display/storage. No look-ahead: every function uses
only the values passed in.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Iterable, Sequence

FORMULA_VERSION = "indicators-1.0.0"


def _closes(candles: Sequence) -> list[float]:
    return [float(c.close) for c in candles]


def sma_series(values: Sequence[float], n: int) -> list[float | None]:
    if n <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(values)
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= n:
            running -= values[i - n]
        if i >= n - 1:
            out[i] = running / n
    return out


def ema_series(values: Sequence[float], n: int) -> list[float | None]:
    if n <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    seed = sum(values[:n]) / n
    out[n - 1] = seed
    k = 2.0 / (n + 1)
    prev = seed
    for i in range(n, len(values)):
        prev = (values[i] - prev) * k + prev
        out[i] = prev
    return out


def rsi_series(closes: Sequence[float], n: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if len(closes) < n + 1:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, n + 1):
        delta = closes[i] - closes[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    avg_gain = gains / n
    avg_loss = losses / n
    out[n] = _rsi_value(avg_gain, avg_loss)
    for i in range(n + 1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gain = max(delta, 0.0)
        loss = max(-delta, 0.0)
        avg_gain = (avg_gain * (n - 1) + gain) / n
        avg_loss = (avg_loss * (n - 1) + loss) / n
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _true_ranges(candles: Sequence) -> list[float]:
    trs: list[float] = []
    for i, c in enumerate(candles):
        high, low = float(c.high), float(c.low)
        if i == 0:
            trs.append(high - low)
        else:
            pc = float(candles[i - 1].close)
            trs.append(max(high - low, abs(high - pc), abs(low - pc)))
    return trs


def atr_series(candles: Sequence, n: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(candles)
    if len(candles) < n + 1:
        return out
    trs = _true_ranges(candles)
    first = sum(trs[1 : n + 1]) / n
    out[n] = first
    prev = first
    for i in range(n + 1, len(candles)):
        prev = (prev * (n - 1) + trs[i]) / n
        out[i] = prev
    return out


def macd_series(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, list[float | None]]:
    f = ema_series(closes, fast)
    s = ema_series(closes, slow)
    macd: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if f[i] is not None and s[i] is not None:
            macd[i] = f[i] - s[i]
    valid = [m for m in macd if m is not None]
    sig_vals = ema_series(valid, signal)
    sig: list[float | None] = [None] * len(closes)
    j = 0
    for i, m in enumerate(macd):
        if m is not None:
            sig[i] = sig_vals[j]
            j += 1
    hist: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if macd[i] is not None and sig[i] is not None:
            hist[i] = macd[i] - sig[i]
    return {"macd": macd, "signal": sig, "hist": hist}


def bollinger_series(closes: Sequence[float], n: int = 20, k: float = 2.0) -> dict[str, list[float | None]]:
    mid = sma_series(closes, n)
    upper: list[float | None] = [None] * len(closes)
    lower: list[float | None] = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        window = closes[i - n + 1 : i + 1]
        m = mid[i]
        if m is None:
            continue
        var = sum((x - m) ** 2 for x in window) / n
        sd = var ** 0.5
        upper[i] = m + k * sd
        lower[i] = m - k * sd
    return {"mid": mid, "upper": upper, "lower": lower}


def adx_series(candles: Sequence, n: int = 14) -> dict[str, list[float | None]]:
    length = len(candles)
    plus_di: list[float | None] = [None] * length
    minus_di: list[float | None] = [None] * length
    adx: list[float | None] = [None] * length
    if length < 2 * n + 1:
        return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}
    trs = _true_ranges(candles)
    plus_dm = [0.0] * length
    minus_dm = [0.0] * length
    for i in range(1, length):
        up = float(candles[i].high) - float(candles[i - 1].high)
        down = float(candles[i - 1].low) - float(candles[i].low)
        plus_dm[i] = up if (up > down and up > 0) else 0.0
        minus_dm[i] = down if (down > up and down > 0) else 0.0
    sm_tr = sum(trs[1 : n + 1])
    sm_p = sum(plus_dm[1 : n + 1])
    sm_m = sum(minus_dm[1 : n + 1])
    dx_vals: list[float] = []
    dx_index: list[int] = []

    def _di(p: float, m: float, tr: float) -> tuple[float, float]:
        if tr == 0:
            return 0.0, 0.0
        return 100.0 * p / tr, 100.0 * m / tr

    p, m = _di(sm_p, sm_m, sm_tr)
    plus_di[n] = p
    minus_di[n] = m
    dx = 100.0 * abs(p - m) / (p + m) if (p + m) > 0 else 0.0
    dx_vals.append(dx)
    dx_index.append(n)
    for i in range(n + 1, length):
        sm_tr = sm_tr - sm_tr / n + trs[i]
        sm_p = sm_p - sm_p / n + plus_dm[i]
        sm_m = sm_m - sm_m / n + minus_dm[i]
        p, m = _di(sm_p, sm_m, sm_tr)
        plus_di[i] = p
        minus_di[i] = m
        dx = 100.0 * abs(p - m) / (p + m) if (p + m) > 0 else 0.0
        dx_vals.append(dx)
        dx_index.append(i)
    if len(dx_vals) < n:
        return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}
    first_adx = sum(dx_vals[:n]) / n
    adx[dx_index[n - 1]] = first_adx
    prev = first_adx
    for j in range(n, len(dx_vals)):
        prev = (prev * (n - 1) + dx_vals[j]) / n
        adx[dx_index[j]] = prev
    return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}


def stochastic_series(candles: Sequence, n: int = 14, d: int = 3) -> dict[str, list[float | None]]:
    length = len(candles)
    k_arr: list[float | None] = [None] * length
    for i in range(n - 1, length):
        window = candles[i - n + 1 : i + 1]
        hh = max(float(c.high) for c in window)
        ll = min(float(c.low) for c in window)
        k_arr[i] = 50.0 if hh == ll else (float(candles[i].close) - ll) / (hh - ll) * 100.0
    valid = [x for x in k_arr if x is not None]
    d_valid = sma_series(valid, d)
    d_arr: list[float | None] = [None] * length
    j = 0
    for i, x in enumerate(k_arr):
        if x is not None:
            d_arr[i] = d_valid[j]
            j += 1
    return {"k": k_arr, "d": d_arr}


def obv_series(candles: Sequence) -> list[float]:
    out: list[float] = []
    running = 0.0
    for i, c in enumerate(candles):
        vol = float(c.volume)
        if i == 0:
            running = vol
        elif float(c.close) > float(candles[i - 1].close):
            running += vol
        elif float(c.close) < float(candles[i - 1].close):
            running -= vol
        out.append(running)
    return out


def roc_series(closes: Sequence[float], n: int = 12) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    for i in range(n, len(closes)):
        base = closes[i - n]
        if base != 0:
            out[i] = (closes[i] - base) / base * 100.0
    return out


def vwap_series(candles: Sequence) -> list[float]:
    """Cumulative session VWAP over the provided series."""
    out: list[float] = []
    pv = 0.0
    vol = 0.0
    for c in candles:
        typical = (float(c.high) + float(c.low) + float(c.close)) / 3.0
        v = float(c.volume)
        pv += typical * v
        vol += v
        out.append(pv / vol if vol > 0 else typical)
    return out


def volume_zscore_series(candles: Sequence, n: int = 20) -> list[float | None]:
    vols = [float(c.volume) for c in candles]
    m = sma_series(vols, n)
    out: list[float | None] = [None] * len(candles)
    for i in range(n - 1, len(candles)):
        mean = m[i]
        if mean is None:
            continue
        window = vols[i - n + 1 : i + 1]
        var = sum((x - mean) ** 2 for x in window) / n
        sd = var ** 0.5
        out[i] = 0.0 if sd == 0 else (vols[i] - mean) / sd
    return out


def swing_low(candles: Sequence, lookback: int = 20) -> float | None:
    """Lowest low of the last `lookback` bars, excluding the current bar's high noise."""
    if len(candles) < lookback:
        return None
    return min(float(c.low) for c in candles[-lookback:])


def swing_high(candles: Sequence, lookback: int = 20) -> float | None:
    if len(candles) < lookback:
        return None
    return max(float(c.high) for c in candles[-lookback:])


def resistance_levels(candles: Sequence, lookback: int = 60, pivot: int = 3) -> list[float]:
    """Pivot highs above, sorted ascending. A pivot high is higher than `pivot` bars on both sides."""
    if len(candles) < 2 * pivot + 1:
        return []
    window = candles[-lookback:]
    levels: list[float] = []
    for i in range(pivot, len(window) - pivot):
        h = float(window[i].high)
        if all(h >= float(window[i - j].high) for j in range(1, pivot + 1)) and all(
            h >= float(window[i + j].high) for j in range(1, pivot + 1)
        ):
            levels.append(h)
    return sorted(set(levels))


def latest_summary(candles: Sequence) -> dict[str, float | None]:
    """Latest value of each indicator, or None when history is too short."""
    closes = _closes(candles)
    out: dict[str, float | None] = {}
    out["sma20"] = sma_series(closes, 20)[-1] if closes else None
    out["sma50"] = sma_series(closes, 50)[-1] if closes else None
    out["sma200"] = sma_series(closes, 200)[-1] if closes else None
    out["ema20"] = ema_series(closes, 20)[-1] if closes else None
    out["rsi14"] = rsi_series(closes, 14)[-1] if closes else None
    out["atr14"] = atr_series(candles, 14)[-1] if candles else None
    macd = macd_series(closes)
    out["macd"] = macd["macd"][-1] if closes else None
    out["macd_signal"] = macd["signal"][-1] if closes else None
    out["macd_hist"] = macd["hist"][-1] if closes else None
    bb = bollinger_series(closes)
    out["bb_upper"] = bb["upper"][-1] if closes else None
    out["bb_mid"] = bb["mid"][-1] if closes else None
    out["bb_lower"] = bb["lower"][-1] if closes else None
    adx = adx_series(candles)
    out["adx14"] = adx["adx"][-1] if candles else None
    out["plus_di"] = adx["plus_di"][-1] if candles else None
    out["minus_di"] = adx["minus_di"][-1] if candles else None
    st = stochastic_series(candles)
    out["stoch_k"] = st["k"][-1] if candles else None
    out["stoch_d"] = st["d"][-1] if candles else None
    out["obv"] = obv_series(candles)[-1] if candles else None
    out["roc12"] = roc_series(closes, 12)[-1] if closes else None
    out["vwap"] = vwap_series(candles)[-1] if candles else None
    out["volume_z"] = volume_zscore_series(candles)[-1] if candles else None
    if len(candles) >= 252:
        last = candles[-252:]
        hi = max(float(c.high) for c in last)
        lo = min(float(c.low) for c in last)
        out["high_52w"] = hi
        out["low_52w"] = lo
        out["range_pos_52w"] = 0.0 if hi == lo else (closes[-1] - lo) / (hi - lo)
    else:
        out["high_52w"] = None
        out["low_52w"] = None
        out["range_pos_52w"] = None
    return out


def dec_or_none(value: float | None, places: str = "0.01") -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(value, 4))).quantize(Decimal(places))


def _unused(_: Iterable) -> None:  # pragma: no cover - keeps imports explicit
    return None
