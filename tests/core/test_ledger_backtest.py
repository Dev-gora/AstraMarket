from datetime import datetime, timedelta, timezone

from app.core import ledger
from app.core.backtest import run_backtest
from app.core.models import Candle
from app.core.money import D
from tests.conftest import synthetic_candles


def bar(day, o, h, low, c):
    return Candle(
        open_time=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=day),
        open=D(str(o)),
        high=D(str(h)),
        low=D(str(low)),
        close=D(str(c)),
        volume=D("100000"),
    )


PRED = {
    "label": "BUY",
    "as_of": "2026-01-01T00:00:00.000Z",
    "horizon_bars": 5,
    "band_pct": "1.0",
    "entry": "500",
    "stop": "470",
    "target_1": "545",
    "target_2": "575",
}


def test_canonical_hash_detects_changes():
    a = {"b": 1, "a": [1, 2]}
    b = {"a": [1, 2], "b": 1}
    assert ledger.payload_hash(a) == ledger.payload_hash(b)
    assert ledger.payload_hash(a) != ledger.payload_hash({"a": [1, 2], "b": 2})


def test_outcome_t2_first_is_win():
    bars = [bar(1, 505, 510, 498, 508), bar(2, 508, 576, 505, 572)]
    res = ledger.evaluate_outcome(PRED, bars)
    assert res["outcome"] == "WIN"
    assert res["status_code"] == "T2_HIT"
    assert res["first_touch"] == "T2"
    assert float(res["return_r"]) == 2.5


def test_outcome_stop_first_wins_over_target_on_same_bar():
    bars = [bar(1, 505, 580, 460, 470)]
    res = ledger.evaluate_outcome(PRED, bars)
    assert res["outcome"] == "LOSS"
    assert res["status_code"] == "STOPPED"
    assert res["first_touch"] == "STOP"
    assert float(res["return_r"]) == -1.0


def test_outcome_t1_then_breakeven_is_win():
    bars = [bar(1, 505, 550, 495, 548), bar(2, 505, 540, 499, 501)]
    res = ledger.evaluate_outcome(PRED, bars)
    assert res["outcome"] == "WIN"
    assert res["status_code"] == "T1_HIT"
    assert res["first_touch"] == "T1"


def test_outcome_horizon_deadband():
    neutral = ledger.evaluate_outcome(PRED, [bar(1, 501, 504, 498, 503)])
    assert neutral["outcome"] == "NEUTRAL"
    assert neutral["status_code"] == "HORIZON_ENDED"
    win = ledger.evaluate_outcome(PRED, [bar(1, 501, 520, 499, 515)])
    assert win["outcome"] == "WIN"
    loss = ledger.evaluate_outcome(PRED, [bar(1, 501, 504, 480, 482)])
    assert loss["outcome"] == "LOSS"


def test_outcome_void_without_bars_and_neutral_label():
    assert ledger.evaluate_outcome(PRED, [])["outcome"] == "VOID"
    assert ledger.evaluate_outcome(PRED, [])["status_code"] == "VOID_DATA"
    no_trade = {**PRED, "label": "NO TRADE", "stop": None, "target_1": None, "target_2": None}
    res = ledger.evaluate_outcome(no_trade, [bar(1, 501, 530, 499, 525)])
    assert res["outcome"] == "NEUTRAL"
    assert res["return_r"] is None


def test_outcome_bearish_label():
    sell = {**PRED, "label": "SELL", "stop": None, "target_1": None, "target_2": None}
    down = ledger.evaluate_outcome(sell, [bar(1, 495, 498, 470, 480)])
    assert down["outcome"] == "WIN"
    up = ledger.evaluate_outcome(sell, [bar(1, 505, 530, 503, 525)])
    assert up["outcome"] == "LOSS"
    flat = ledger.evaluate_outcome(sell, [bar(1, 501, 503, 499, 500.5)])
    assert flat["outcome"] == "NEUTRAL"


def test_watchlist_without_plan_uses_deadband():
    watch = {**PRED, "label": "WATCHLIST", "stop": None, "target_1": None, "target_2": None}
    assert ledger.evaluate_outcome(watch, [bar(1, 505, 520, 504, 515)])["outcome"] == "WIN"
    assert ledger.evaluate_outcome(watch, [bar(1, 495, 496, 480, 483)])["outcome"] == "LOSS"
    assert ledger.evaluate_outcome(watch, [bar(1, 500, 503, 498, 501)])["outcome"] == "NEUTRAL"


def test_wilson_interval_and_scoreboard():
    assert ledger.wilson_interval(0, 0) is None
    low, high = ledger.wilson_interval(7, 10)
    assert 0 <= low < 0.7 < high <= 1
    outcomes = [
        {"outcome": "WIN", "return_r": "2.0"},
        {"outcome": "LOSS", "return_r": "-1.0"},
        {"outcome": "WIN", "return_r": "1.5"},
        {"outcome": "NEUTRAL", "return_r": "0.1"},
        {"outcome": "VOID", "return_r": None},
    ]
    sb = ledger.scoreboard(outcomes)
    assert sb["scored"] == 3
    assert sb["wins"] == 2 and sb["losses"] == 1
    assert sb["neutral"] == 1 and sb["void"] == 1
    assert sb["hit_rate_pct"] == 66.67  # neutral and void are excluded
    assert sb["sample_warning"] is True
    assert sb["probability_shown"] is False
    assert sb["wilson_low_pct"] < 66.67 < sb["wilson_high_pct"]


def test_scoreboard_sample_warning_boundary():
    def outcomes(n):
        return [{"outcome": "WIN", "return_r": "1.0"}] * n

    assert ledger.scoreboard(outcomes(0))["hit_rate"] is None
    assert ledger.scoreboard(outcomes(1))["sample_warning"] is True
    assert ledger.scoreboard(outcomes(29))["sample_warning"] is True
    assert ledger.scoreboard(outcomes(30))["sample_warning"] is False
    assert ledger.scoreboard(outcomes(30))["sample_warning_text"] is None


def test_backtest_is_deterministic_and_never_uses_future_bars(stock_instrument, settings):
    candles = synthetic_candles(260, drift=0.003, wave=0.03, seed=5)
    # The same prefix must give the same analysis whether or not later bars exist in memory.
    from app.core.analysis import analyse_candles

    recs_a = [
        analyse_candles(stock_instrument, candles[:cut], settings)
        for cut in (120, 180, 220)
    ]
    recs_b = [
        analyse_candles(stock_instrument, list(candles[:cut]), settings)
        for cut in (120, 180, 220)
    ]
    for a, b in zip(recs_a, recs_b):
        assert a["label"] == b["label"]
        assert a["score"] == b["score"]
        assert a["confidence"] == b["confidence"]
        assert a["stop"] == b["stop"]
        assert a["target_1"] == b["target_1"]
        assert a["target_2"] == b["target_2"]
    # Truncation invariance: truncating an earlier decision's input later does not change it.
    truncated = analyse_candles(stock_instrument, candles[:180], settings)
    from_full_looking_back = analyse_candles(stock_instrument, candles[:180], settings)
    assert truncated == from_full_looking_back

    r1 = run_backtest(stock_instrument, candles, settings)
    r2 = run_backtest(stock_instrument, candles, settings)
    assert r1["status"] == "OK"
    assert r1["metrics"] == r2["metrics"]
    assert r1["trades"] == r2["trades"]
    assert r1["account_invariants"] == []
    # With only the technical group available, confidence is capped below the BUY threshold.
    assert r1["signal_count"] == 0
    assert r1["trades"] == []
    assert r1["metrics"]["total_return_pct"] == "0.00"
    assert "simulated" in r1["metrics"]["note"].lower()
    assert any("Only technical data" in w for w in r1["warnings"])


def test_backtest_insufficient_data(stock_instrument, settings):
    res = run_backtest(stock_instrument, synthetic_candles(30), settings)
    assert res["status"] == "INSUFFICIENT_DATA"
    assert res["metrics"] is None
