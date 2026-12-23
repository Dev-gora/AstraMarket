from datetime import datetime, timezone

import pytest

from app.core import indicators as ind
from app.core.analysis import analyse_candles, compute_confidence, technical_score
from app.core.decision import find_banned_words
from app.core.models import Candle
from app.core.money import D

from tests.conftest import make_candle, synthetic_candles


def _rising(n, start=100.0, step=1.0):
    return [make_candle(i, start + i * step, spread=1.0) for i in range(n)]


def test_sma_series_hand_values():
    assert ind.sma_series([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]
    assert ind.sma_series([1, 2], 3) == [None, None]


def test_ema_seed_and_update():
    out = ind.ema_series([1, 2, 3, 4, 5], 3)
    assert out[0] is None and out[1] is None
    assert out[2] == 2.0
    assert out[3] == pytest.approx(3.0)
    assert out[4] == pytest.approx(4.0)


def test_rsi_extremes():
    up = [float(x) for x in range(1, 30)]
    down = list(reversed(up))
    assert ind.rsi_series(up, 14)[-1] == 100.0
    assert ind.rsi_series(down, 14)[-1] == pytest.approx(0.0)
    flat = [100.0] * 30
    assert ind.rsi_series(flat, 14)[-1] == 50.0
    assert ind.rsi_series([1, 2, 3], 14)[-1] is None


def test_atr_constant_range():
    candles = [make_candle(i, 100 + i, spread=1.0) for i in range(30)]
    atr = ind.atr_series(candles, 14)
    assert atr[13] is None
    assert atr[14] == pytest.approx(2.0)
    assert atr[-1] == pytest.approx(2.0)
    assert ind.atr_series(candles[:10], 14)[-1] is None


def test_bollinger_constant_series_has_zero_width():
    closes = [100.0] * 30
    bb = ind.bollinger_series(closes, 20, 2.0)
    assert bb["mid"][-1] == pytest.approx(100.0)
    assert bb["upper"][-1] == pytest.approx(100.0)
    assert bb["lower"][-1] == pytest.approx(100.0)


def test_macd_constant_series_is_zero():
    closes = [50.0] * 60
    m = ind.macd_series(closes)
    assert m["macd"][-1] == pytest.approx(0.0)
    assert m["signal"][-1] == pytest.approx(0.0)
    assert m["hist"][-1] == pytest.approx(0.0)


def test_adx_on_linear_uptrend():
    candles = _rising(60)
    adx = ind.adx_series(candles, 14)
    assert adx["adx"][-1] is not None
    assert adx["adx"][-1] > 50
    assert adx["plus_di"][-1] > adx["minus_di"][-1]


def test_stochastic_on_uptrend_is_high():
    st = ind.stochastic_series(_rising(40), 14, 3)
    assert st["k"][-1] is not None and st["k"][-1] > 90
    assert st["d"][-1] is not None


def test_obv_roc_vwap_volume_z():
    candles = [make_candle(i, 100 + i, volume=10, spread=1.0) for i in range(5)]
    assert ind.obv_series(candles) == [10.0, 20.0, 30.0, 40.0, 50.0]
    assert ind.roc_series([100.0, 110.0], 1)[-1] == pytest.approx(10.0)
    flat = [Candle(datetime(2025, 1, 1, tzinfo=timezone.utc), D("100"), D("100"), D("100"), D("100"), D("10"))]
    second = Candle(datetime(2025, 1, 2, tzinfo=timezone.utc), D("110"), D("110"), D("110"), D("110"), D("10"))
    vwap = ind.vwap_series(flat + [second])
    assert vwap[-1] == pytest.approx(105.0)
    z = ind.volume_zscore_series([make_candle(i, 100, volume=(100 if i < 19 else 500)) for i in range(20)], 20)
    assert z[-1] is not None and z[-1] > 1


def test_indicators_are_causal_prefix_stable():
    candles = synthetic_candles(220)
    for fn in (
        lambda c: ind.sma_series([float(x.close) for x in c], 20),
        lambda c: ind.ema_series([float(x.close) for x in c], 20),
        lambda c: ind.rsi_series([float(x.close) for x in c], 14),
        lambda c: ind.atr_series(c, 14),
        lambda c: ind.macd_series([float(x.close) for x in c])["hist"],
        lambda c: ind.bollinger_series([float(x.close) for x in c])["upper"],
        lambda c: ind.adx_series(c)["adx"],
        lambda c: ind.stochastic_series(c)["d"],
        lambda c: ind.roc_series([float(x.close) for x in c], 12),
    ):
        full = fn(candles)
        for cut in (100, 150, 219):
            prefix = fn(candles[:cut])
            assert prefix[-1] == pytest.approx(full[cut - 1]) or prefix[-1] is None


def test_technical_score_needs_history():
    short = technical_score(synthetic_candles(30))
    assert short["status"] == "INSUFFICIENT_DATA"
    assert short["score"] is None
    long = technical_score(synthetic_candles(260, drift=0.002))
    assert long["status"] == "OK"
    assert -100 <= long["score"] <= 100
    assert set(long["components"]) == {"trend", "momentum", "volume"}
    assert technical_score(synthetic_candles(260, drift=0.002)) == long  # deterministic


def test_technical_score_direction_follows_trend():
    up = technical_score(synthetic_candles(260, drift=0.004, wave=0.01, seed=1))
    down = technical_score(synthetic_candles(260, drift=-0.004, wave=0.01, seed=1))
    assert up["score"] > 20
    assert down["score"] < -20


def test_confidence_formula_and_cap():
    res = compute_confidence(60.0, [(60.0, 0.35)], 25.0)
    assert res["confidence"] == 35.0  # capped at coverage + 10
    assert res["parts"]["agreement"] == 100.0
    assert res["parts"]["strength"] == pytest.approx(85.71, abs=0.01)
    full = compute_confidence(60.0, [(60.0, 0.35)], 100.0)
    expected = 0.25 * 100 + 0.25 * 100 + 0.15 * (60 / 70 * 100) + 0.20 * 50 + 0.15 * 50
    assert full["confidence"] == pytest.approx(expected, abs=0.05)


def test_analyse_candles_system_states_and_honest_limits(stock_instrument, settings):
    few = analyse_candles(stock_instrument, synthetic_candles(20), settings)
    assert few["label"] == "INSUFFICIENT_DATA"
    assert few["rule_id"] == "R-02"
    assert "learning tool, not investment advice" in few["explanation"]["text"]

    stale = analyse_candles(stock_instrument, synthetic_candles(120), settings, data_status="DATA_STALE")
    assert stale["label"] == "DATA_STALE"
    assert stale["rule_id"] == "R-03"

    unavail = analyse_candles(stock_instrument, synthetic_candles(120), settings, data_status="DATA_UNAVAILABLE")
    assert unavail["label"] == "DATA_UNAVAILABLE"

    rec = analyse_candles(stock_instrument, synthetic_candles(300, drift=0.004, wave=0.01), settings)
    assert rec["label"] in ("BUY", "WATCHLIST", "NO TRADE", "IGNORE", "HOLD")
    assert rec["probability"] is None
    assert rec["ev"] is None
    assert rec["confidence"] <= 30.0  # single data group of five required: coverage 20%, cap coverage + 10
    assert rec["coverage"] == 0.2
    assert "fundamental" in rec["missing_groups"]
    assert rec["explanation"]["text"]
    assert find_banned_words(rec["explanation"]["text"]) == []
    assert "not investment advice" in rec["explanation"]["text"]
    assert str(rec["stop"]) in rec["explanation"]["text"] or rec["stop"] is None
    # A single module can never create a BUY label.
    for drift in (0.004, -0.004, 0.0, 0.0005):
        r = analyse_candles(stock_instrument, synthetic_candles(300, drift=drift, wave=0.02), settings)
        assert r["label"] != "BUY"


def test_analyse_candles_crypto_instrument(crypto_instrument, settings):
    rec = analyse_candles(crypto_instrument, synthetic_candles(300, start_price=100, drift=0.0005), settings)
    assert rec["currency"] == "USDT"
    assert rec["confidence"] <= 60.0
    assert rec["label"] in ("WATCHLIST", "NO TRADE", "IGNORE", "HOLD")
    if rec["risk_plan"] and rec["risk_plan"]["actionable"]:
        assert D(rec["risk_plan"]["sizing"]["units"]) % D("0.0001") == 0
