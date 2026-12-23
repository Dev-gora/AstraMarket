"""Yahoo Finance chart JSON parser (unofficial, free public endpoint).

Daily bars are adjusted for splits and dividends when Yahoo provides adjclose.
The adjustment scales open/high/low/close by adjclose/close; volume is unchanged.
Bars are normalised to the UTC calendar date (00:00 UTC).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ...core.models import Candle

SOURCE_YAHOO = "YAHOO"


def _dec(value: float) -> Decimal:
    return Decimal(str(round(float(value), 6)))


def parse_chart(payload: Any, symbol: str = "") -> dict[str, Any]:
    """Parse a Yahoo v8 chart response into adjusted daily candles, events, and counts."""
    if not isinstance(payload, dict) or not isinstance(payload.get("chart"), dict):
        raise ValueError("Not a Yahoo chart response")
    chart = payload["chart"]
    if chart.get("error"):
        err = chart["error"]
        raise ValueError(f"Yahoo error: {err.get('description') or err.get('code')}")
    results = chart.get("result") or []
    if not results:
        raise ValueError("Yahoo chart response has no result")
    result = results[0]
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    indicators = result.get("indicators") or {}
    quotes = indicators.get("quote") or [{}]
    quote = quotes[0] if quotes else {}
    adj_list = (indicators.get("adjclose") or [{}])[0].get("adjclose") if indicators.get("adjclose") else None

    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    candles: list[Candle] = []
    skipped = 0
    seen: set[str] = set()
    for idx, ts in enumerate(timestamps):
        try:
            if ts is None:
                raise ValueError("no timestamp")
            o = opens[idx] if idx < len(opens) else None
            h = highs[idx] if idx < len(highs) else None
            low = lows[idx] if idx < len(lows) else None
            c = closes[idx] if idx < len(closes) else None
            v = volumes[idx] if idx < len(volumes) else 0
            if o is None or h is None or low is None or c is None or min(o, h, low, c) <= 0:
                raise ValueError("missing or non-positive price")
            adj = adj_list[idx] if adj_list is not None and idx < len(adj_list) else None
            factor = (float(adj) / float(c)) if (adj is not None and float(adj) > 0) else 1.0
            o, h, low, c = float(o) * factor, float(h) * factor, float(low) * factor, float(c) * factor
            h = max(h, o, c)
            low = min(low, o, c)
            vol = float(v) if v is not None and float(v) > 0 else 0.0
            dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
            day = dt.replace(hour=0, minute=0, second=0, microsecond=0)
            key = day.strftime("%Y-%m-%d")
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            candles.append(
                Candle(
                    open_time=day,
                    open=_dec(o),
                    high=_dec(h),
                    low=_dec(low),
                    close=_dec(c),
                    volume=_dec(vol),
                    source=SOURCE_YAHOO,
                    is_final=True,
                )
            )
        except (ValueError, TypeError, ArithmeticError):
            skipped += 1
            continue
    candles.sort(key=lambda c: c.open_time)

    events = result.get("events") or {}
    dividends: list[dict[str, Any]] = []
    for item in (events.get("dividends") or {}).values():
        try:
            dividends.append(
                {
                    "ex_date": datetime.fromtimestamp(int(item["date"]), tz=timezone.utc).strftime("%Y-%m-%d"),
                    "amount": str(round(float(item.get("amount", 0)), 6)),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    splits: list[dict[str, Any]] = []
    for item in (events.get("splits") or {}).values():
        try:
            splits.append(
                {
                    "ex_date": datetime.fromtimestamp(int(item["date"]), tz=timezone.utc).strftime("%Y-%m-%d"),
                    "numerator": float(item.get("numerator", 1)),
                    "denominator": float(item.get("denominator", 1)),
                    "split_ratio": str(item.get("splitRatio") or f"{item.get('numerator', 1)}:{item.get('denominator', 1)}"),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return {
        "symbol": symbol or meta.get("symbol") or "",
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "instrument_type": meta.get("instrumentType"),
        "candles": candles,
        "skipped": skipped,
        "dividends": sorted(dividends, key=lambda d: d["ex_date"]),
        "splits": sorted(splits, key=lambda d: d["ex_date"]),
        "adjusted": adj_list is not None,
    }


def chart_params(period1: int, period2: int) -> dict[str, str]:
    return {"period1": str(int(period1)), "period2": str(int(period2)), "interval": "1d", "events": "div,split", "includeAdjustedClose": "true"}


def chart_url(symbol: str) -> str:
    from urllib.parse import quote

    return f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}"
