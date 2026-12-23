"""CoinDCX public market-data parsers (USDT spot pairs only)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ...core.models import Candle, DataValidationError
from ...core.money import D

MAX_CANDLES_PER_CALL = 1000
COINDCX_REQUESTS_PER_MINUTE = 100
DISALLOWED_BASE = {"USDT", "USDC", "DAI", "BUSD", "TUSD", "FDUSD", "INR"}
LEVERAGED_HINTS = ("3L", "3S", "2L", "2S", "5L", "5S", "BULL", "BEAR", "UP", "DOWN")


def filter_usdt_pairs(pairs: list[dict[str, Any]], max_pairs: int = 20) -> dict[str, Any]:
    """Keep USDT-quoted, non-stablecoin, non-leveraged spot pairs. Reject INR and other quotes."""
    kept: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for p in pairs:
        base = str(p.get("base_asset") or "").upper()
        quote = str(p.get("quote_asset") or "").upper()
        status = str(p.get("status") or "active").lower()
        code = str(p.get("pair_code") or p.get("symbol") or "").upper()
        reason = None
        if quote != "USDT":
            reason = "QUOTE_NOT_ALLOWED"
        elif base in DISALLOWED_BASE:
            reason = "STABLECOIN_BASE"
        elif any(base.endswith(h) for h in LEVERAGED_HINTS) or any(code.split("_")[0].endswith(h) for h in LEVERAGED_HINTS) or " " in code:
            reason = "LEVERAGED_TOKEN"
        elif status not in ("active", "activated", "ok"):
            reason = "INSTRUMENT_SUSPENDED"
        elif not base:
            reason = "MISSING_BASE"
        if reason:
            rejected.append({"pair": code, "reason": reason})
        else:
            kept.append(p)
    kept = kept[:max_pairs]
    return {"kept": kept, "rejected": rejected}


def parse_markets_details(data: Any) -> list[dict[str, Any]]:
    """Normalise the markets_details payload into simple pair dicts."""
    items = data if isinstance(data, list) else (data.get("data") if isinstance(data, dict) else [])
    out: list[dict[str, Any]] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        # CoinDCX names the quote currency "base_currency_short_name" (for example USDT)
        # and the traded coin "target_currency_short_name" (for example BTC).
        # Verified against the live endpoint on 2026-12-18.
        quote = item.get("base_currency_short_name") or item.get("quote_asset") or ""
        base = item.get("target_currency_short_name") or item.get("base_asset") or ""
        if isinstance(base, list):
            base = base[0] if base else ""
        if isinstance(quote, list):
            quote = quote[0] if quote else ""
        pair_code = item.get("pair") or item.get("coindcx_name") or item.get("symbol") or ""
        tick = item.get("tick_size")
        if tick is None and item.get("base_currency_precision") is not None:
            try:
                tick = str(Decimal(1).scaleb(-int(item["base_currency_precision"])))
            except (ValueError, TypeError):
                tick = None
        step = item.get("qty_step") or item.get("step_size") or item.get("step")
        if step is None and item.get("target_currency_precision") is not None:
            try:
                step = str(Decimal(1).scaleb(-int(item["target_currency_precision"])))
            except (ValueError, TypeError):
                step = None
        out.append(
            {
                "pair_code": str(pair_code),
                "symbol": str(item.get("symbol") or pair_code),
                "base_asset": str(base).upper(),
                "quote_asset": str(quote).upper(),
                "status": str(item.get("status") or item.get("active") or "active"),
                "tick_size": str(tick if tick is not None else "0.0001"),
                "qty_step": str(step if step is not None else "0.0001"),
                "min_qty": str(item.get("min_quantity") or "0"),
                "min_value": str(item.get("min_notional") or "0"),
                "raw": item,
            }
        )
    return out


def parse_candles(data: Any, symbol: str = "", source: str = "COINDCX") -> list[Candle]:
    """Parse CoinDCX candle arrays [timestamp_ms, open, high, low, close, volume].

    CoinDCX returns newest first. This function reverses the list and caps the call at 1000 candles.
    Timestamps may be in seconds or milliseconds; both are accepted.
    """
    if isinstance(data, dict):
        data = data.get("data") or data.get("candles") or []
    if not isinstance(data, list):
        raise ValueError("CoinDCX candles payload must be a list")
    if len(data) > MAX_CANDLES_PER_CALL:
        raise ValueError(f"CoinDCX allows at most {MAX_CANDLES_PER_CALL} candles per call")
    parsed: list[tuple[datetime, list[Any]]] = []
    for entry in data:
        if isinstance(entry, dict):
            ts = entry.get("time") or entry.get("timestamp") or entry.get("t")
            vals = [entry.get("open"), entry.get("high"), entry.get("low"), entry.get("close"), entry.get("volume")]
        elif isinstance(entry, (list, tuple)) and len(entry) >= 6:
            ts = entry[0]
            vals = list(entry[1:6])
        else:
            raise DataValidationError("BAD_CANDLE", "unexpected candle shape")
        ts_f = float(ts)
        if ts_f > 1e11:
            ts_f /= 1000.0
        dt = datetime.fromtimestamp(ts_f, tz=timezone.utc)
        parsed.append((dt, vals))
    # Descending input becomes ascending. Sort defensively and drop duplicate timestamps.
    parsed.sort(key=lambda x: x[0])
    seen: set[datetime] = set()
    out: list[Candle] = []
    for dt, vals in parsed:
        if dt in seen:
            continue
        seen.add(dt)
        try:
            o, h, low, c, v = (D(str(x)) for x in vals)
            out.append(Candle(open_time=dt, open=o, high=h, low=low, close=c, volume=v, source=source))
        except (DataValidationError, ArithmeticError, ValueError) as exc:
            raise DataValidationError("BAD_CANDLE", f"invalid candle at {dt.isoformat()}: {exc}") from exc
    return out


def chunk_time_range(start_ms: int, end_ms: int, step_ms: int) -> list[tuple[int, int]]:
    """Split a history request into windows (at most 1000 bars each) for pagination."""
    if end_ms <= start_ms or step_ms <= 0:
        return []
    windows: list[tuple[int, int]] = []
    cursor = end_ms
    while cursor > start_ms:
        lower = max(start_ms, cursor - step_ms * MAX_CANDLES_PER_CALL)
        windows.append((lower, cursor))
        cursor = lower
    return windows


def parse_ticker(data: Any) -> dict[str, str | None]:
    """Parse one ticker item into canonical fields."""
    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        raise ValueError("Ticker payload must be an object")
    return {
        "symbol": data.get("market") or data.get("symbol") or data.get("pair"),
        "last_price": str(data.get("last_price")) if data.get("last_price") is not None else None,
        "volume": str(data.get("volume")) if data.get("volume") is not None else None,
        "high": str(data.get("high")) if data.get("high") is not None else None,
        "low": str(data.get("low")) if data.get("low") is not None else None,
        "timestamp": str(data.get("timestamp")) if data.get("timestamp") is not None else None,
    }
