from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.database import Database  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.core.models import Candle, Instrument  # noqa: E402
from app.core.money import D  # noqa: E402


def make_candle(i: int, close: float, start: datetime | None = None, volume: float = 1000, spread: float = 1.0):
    start = start or datetime(2025, 1, 1, tzinfo=timezone.utc)
    day = start + timedelta(days=i)
    o = close
    h = close + spread
    low = close - spread
    c = close
    return Candle(
        open_time=day,
        open=D(str(round(o, 2))),
        high=D(str(round(h, 2))),
        low=D(str(round(low, 2))),
        close=D(str(round(c, 2))),
        volume=D(str(int(volume))),
        source="SYNTHETIC_TEST",
    )


def synthetic_candles(n: int = 300, start_price: float = 100.0, drift: float = 0.002, wave: float = 0.04, seed: int = 3):
    """Clearly synthetic test series. Not market data."""
    out = []
    price = start_price
    for i in range(n):
        price = price * (1.0 + drift + wave / 30.0 * math.sin(i / 7.0 + seed))
        volume = 1000 + (i % 13) * 50
        out.append(make_candle(i, price, volume=volume, spread=max(0.5, price * 0.01)))
    return out


@pytest.fixture
def settings():
    return load_settings()


@pytest.fixture
def tmp_db(tmp_path):
    db = Database(tmp_path / "test.db")
    yield db
    db.close()


@pytest.fixture
def stock_instrument():
    return Instrument(
        id="ins_test_alpha",
        market="IN_STOCK",
        exchange="NSE",
        symbol="TESTALPHA",
        name="Synthetic Test Alpha",
        currency="INR",
        tick_size=D("0.05"),
        qty_step=D("1"),
        min_qty=D("1"),
        sector="Test",
        is_beginner_universe=True,
    )


@pytest.fixture
def crypto_instrument():
    return Instrument(
        id="ins_test_coin",
        market="CRYPTO",
        exchange="COINDCX",
        symbol="TESTCOIN_USDT",
        name="Synthetic Test Coin",
        currency="USDT",
        timezone="UTC",
        tick_size=D("0.0001"),
        qty_step=D("0.0001"),
        min_qty=D("0.0001"),
        min_value=D("1"),
    )
