"""Deterministic DEMO data generator.

Every instrument and candle created here is labelled DEMO_SYNTHETIC.
It is not market data and must never be shown as real prices.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ..core.models import Candle, Instrument
from ..core.money import D

DEMO_FLAG = "DEMO_SYNTHETIC"
DEMO_DISCLAIMER = "Demo data is synthetic and generated for practice only. It is not real market data."


def _r2(value: float) -> Decimal:
    return Decimal(str(round(value, 2)))


def generate_candles(
    instrument_id: str,
    start_price: float,
    start: datetime,
    bars: int = 260,
    seed: int = 7,
    drift: float = 0.0006,
    vol: float = 0.012,
    wave: float = 0.06,
    base_volume: float = 900_000,
) -> list[Candle]:
    rng = random.Random(seed)
    out: list[Candle] = []
    price = start_price
    day = start
    for i in range(bars):
        # Deterministic trend + cycle + noise. No real market input.
        cycle = math.sin(i / 18.0) * wave / 18.0
        shock = rng.gauss(drift + cycle, vol)
        open_p = price
        close_p = max(1.0, open_p * (1.0 + shock))
        hi = max(open_p, close_p) * (1.0 + abs(rng.gauss(0.004, 0.004)))
        lo = min(open_p, close_p) * (1.0 - abs(rng.gauss(0.004, 0.004)))
        volume = max(1000, int(base_volume * (1.0 + rng.gauss(0, 0.25)) * (1.0 + abs(shock) * 12)))
        open_d, high_d, low_d, close_d = _r2(open_p), _r2(hi), _r2(lo), _r2(close_p)
        if high_d < max(open_d, close_d):
            high_d = max(open_d, close_d)
        if low_d > min(open_d, close_d):
            low_d = min(open_d, close_d)
        out.append(
            Candle(
                open_time=day,
                open=open_d,
                high=high_d,
                low=low_d,
                close=close_d,
                volume=D(volume),
                source=DEMO_FLAG,
            )
        )
        price = close_p
        day = day + timedelta(days=1)
    return out


def demo_instruments() -> list[Instrument]:
    return [
        Instrument(
            id="ins_demo_alpha",
            market="IN_STOCK",
            exchange="NSE",
            symbol="DEMO-ALPHA",
            name="Demo Synthetic Alpha (not real data)",
            currency="INR",
            tick_size=D("0.05"),
            qty_step=D("1"),
            min_qty=D("1"),
            sector="Demo Tech",
            is_beginner_universe=True,
            metadata={"demo": True, "source": DEMO_FLAG},
        ),
        Instrument(
            id="ins_demo_beta",
            market="IN_STOCK",
            exchange="NSE",
            symbol="DEMO-BETA",
            name="Demo Synthetic Beta (not real data)",
            currency="INR",
            tick_size=D("0.05"),
            qty_step=D("1"),
            min_qty=D("1"),
            sector="Demo Finance",
            is_beginner_universe=True,
            metadata={"demo": True, "source": DEMO_FLAG},
        ),
        Instrument(
            id="ins_demo_gamma",
            market="IN_STOCK",
            exchange="NSE",
            symbol="DEMO-GAMMA",
            name="Demo Synthetic Gamma (not real data)",
            currency="INR",
            tick_size=D("0.05"),
            qty_step=D("1"),
            min_qty=D("1"),
            sector="Demo Consumer",
            is_beginner_universe=True,
            metadata={"demo": True, "source": DEMO_FLAG},
        ),
        Instrument(
            id="ins_demo_btc",
            market="CRYPTO",
            exchange="COINDCX",
            symbol="DEMO-BTC_USDT",
            name="Demo Synthetic Coin (not real data)",
            currency="USDT",
            timezone="UTC",
            tick_size=D("0.0001"),
            qty_step=D("0.0001"),
            min_qty=D("0.0001"),
            min_value=D("1"),
            sector="Crypto",
            is_beginner_universe=True,
            metadata={"demo": True, "source": DEMO_FLAG, "base_asset": "DEMO", "quote_asset": "USDT"},
        ),
    ]


def demo_series(instrument_id: str, start: datetime) -> list[Candle]:
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    if instrument_id == "ins_demo_alpha":
        return generate_candles(instrument_id, 500.0, start, seed=11, drift=0.0012, vol=0.011, wave=0.09)
    if instrument_id == "ins_demo_beta":
        return generate_candles(instrument_id, 820.0, start, seed=23, drift=-0.0008, vol=0.013, wave=0.07)
    if instrument_id == "ins_demo_gamma":
        return generate_candles(instrument_id, 300.0, start, seed=5, drift=0.0002, vol=0.010, wave=0.10)
    if instrument_id == "ins_demo_btc":
        return generate_candles(instrument_id, 100.0, start, seed=31, drift=0.0009, vol=0.022, wave=0.12, base_volume=50_000)
    raise KeyError(instrument_id)


def demo_start_date() -> datetime:
    return datetime(2025, 11, 1, tzinfo=timezone.utc)
