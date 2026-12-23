
from app.core.decision import DecisionInput, decide, explanation_record, find_banned_words


def base(**kw):
    data = dict(
        held=False,
        market="IN_STOCK",
        score=60.0,
        confidence=60.0,
        setup_ok=True,
        trigger_met=True,
        rr_primary=2.0,
        net_rr_primary=1.7,
        risk_plan_ok=True,
    )
    data.update(kw)
    return DecisionInput(**data)


def test_system_states_have_highest_priority():
    assert decide(base(data_status="DATA_UNAVAILABLE", stop_hit=True)).label == "DATA_UNAVAILABLE"
    assert decide(base(data_status="INSUFFICIENT_DATA")).label == "INSUFFICIENT_DATA"
    assert decide(base(data_status="DATA_STALE", score=99)).label == "DATA_STALE"
    assert decide(base(data_status="DATA_UNAVAILABLE")).rule_id == "R-01"
    assert decide(base(data_status="INSUFFICIENT_DATA")).rule_id == "R-02"
    assert decide(base(data_status="DATA_STALE")).rule_id == "R-03"


def test_suitability_gate():
    d = decide(base(suitability_fail="PENNY_STOCK", score=95, confidence=95))
    assert d.label == "IGNORE" and "PENNY_STOCK" in d.reasons
    held = decide(base(held=True, suitability_fail="PENNY_STOCK"))
    assert held.label == "SELL" and held.urgency == "HIGH" and "SUITABILITY_EXIT" in held.reasons


def test_stop_hit_overrides_positive_score():
    d = decide(base(held=True, stop_hit=True, score=80, confidence=90))
    assert d.label == "SELL"
    assert d.urgency == "HIGH"
    assert "STOP_HIT" in d.reasons and "RISK_OVERRIDE" in d.reasons
    assert d.rule_id == "R-05"
    not_held = decide(base(stop_hit=True))
    assert not_held.label == "IGNORE" and "NEGATIVE_OUTLOOK" in not_held.reasons


def test_major_red_flag():
    assert decide(base(major_red_flag=True)).label == "WATCHLIST"
    held = decide(base(held=True, major_red_flag=True))
    assert held.label == "PARTIAL SELL" and "MAJOR_RED_FLAG" in held.reasons


def test_negative_and_neutral_score_bands():
    assert decide(base(score=-75, confidence=70)).label == "IGNORE"
    assert decide(base(held=True, score=-75, confidence=70)).label == "SELL"
    assert decide(base(score=-50, confidence=60)).label == "IGNORE"
    assert decide(base(held=True, score=-50, confidence=60)).label == "SELL"
    assert decide(base(score=-20, confidence=55)).label == "IGNORE"
    assert decide(base(held=True, score=-20, confidence=55)).label == "PARTIAL SELL"
    # At S = -15 the table rows R-09 and R-10 overlap. First match wins, so R-09 applies.
    assert decide(base(score=-15, confidence=80)).label == "IGNORE"
    assert decide(base(held=True, score=-15, confidence=80)).label == "PARTIAL SELL"
    assert decide(base(score=-14.99, confidence=80)).label == "NO TRADE"
    assert decide(base(held=True, score=-14.99, confidence=80)).label == "HOLD"
    assert decide(base(score=0)).label == "NO TRADE"
    assert decide(base(held=True, score=0)).label == "HOLD"
    assert decide(base(score=14.99, confidence=80)).label == "NO TRADE"
    assert decide(base(score=15, confidence=55)).label == "WATCHLIST"
    assert decide(base(held=True, score=15, confidence=55)).label == "HOLD"
    assert decide(base(score=15, confidence=49.99)).label == "NO TRADE"
    assert decide(base(score=25, confidence=49.99)).reasons == ["LOW_CONFIDENCE"]
    assert decide(base(score=-30, confidence=49.99)).label == "NO TRADE"
    assert decide(base(held=True, score=-30, confidence=49.99)).label == "HOLD"
    assert decide(base(held=True, score=-45, confidence=54.99)).reasons == ["LOW_CONFIDENCE"]


def test_buy_boundaries():
    assert decide(base(score=39.99, confidence=55)).label == "WATCHLIST"
    d = decide(base(score=40, confidence=55))
    assert d.label == "BUY" and d.rule_id == "R-15"
    assert d.conviction == "LOW"
    # High conviction rule: S >= 70, C >= 65, R:R >= 2.0, net >= 1.7.
    high = decide(base(score=70, confidence=65, rr_primary=2.0, net_rr_primary=1.7))
    assert high.conviction == "HIGH"
    almost = decide(base(score=70, confidence=64.99, rr_primary=2.0, net_rr_primary=1.7))
    assert almost.label == "BUY" and almost.conviction == "MEDIUM"
    mid = decide(base(score=60, confidence=60, rr_primary=2.0, net_rr_primary=1.7))
    assert mid.conviction == "MEDIUM"
    low_vol = decide(base(score=70, confidence=65, rr_primary=2.0, net_rr_primary=1.7, stress_ev=-0.2))
    assert low_vol.label == "WATCHLIST"


def test_buy_ordered_fallbacks():
    assert decide(base(score=75, confidence=75, event_wait=True)).label == "WATCHLIST"
    assert decide(base(score=75, confidence=75, event_wait=True)).reasons == ["EVENT_WAIT"]
    assert decide(base(score=75, confidence=75, regime_cap=True)).reasons == ["REGIME_CAP"]
    assert decide(base(score=75, confidence=75, trigger_met=False)).reasons == ["TRIGGER_NEEDED"]
    assert decide(base(score=75, confidence=75, entry_zone_missed=True)).label == "NO TRADE"
    assert decide(base(score=75, confidence=75, entry_zone_missed=True)).reasons[0] == "ENTRY_ZONE_MISSED"
    assert decide(base(score=60, confidence=54.99)).reasons == ["LOW_CONFIDENCE"]
    assert decide(base(score=60, confidence=60, rr_primary=1.49, net_rr_primary=1.5)).reasons == ["POOR_RR"]
    assert decide(base(score=60, confidence=60, rr_primary=1.6, net_rr_primary=1.29)).reasons == ["POOR_RR"]
    assert decide(base(score=60, confidence=60, risk_plan_ok=False, risk_reason="STOP_TOO_WIDE_FOR_SAFE_SIZE")).reasons == [
        "STOP_TOO_WIDE_FOR_SAFE_SIZE"
    ]
    assert decide(base(score=60, confidence=60, limits_block=True)).label == "NO TRADE"
    assert decide(base(score=60, confidence=60, ev=-0.05)).label == "NO TRADE"
    assert decide(base(score=60, confidence=60, ev=-0.05)).reasons == ["NEGATIVE_EXPECTED_VALUE"]
    assert decide(base(score=60, confidence=60, ev=0.2, stress_ev=-0.01)).reasons == ["NEGATIVE_EV_UNDER_STRESS"]
    # No probability -> EV is None -> BUY allowed with break-even shown elsewhere.
    assert decide(base(score=60, confidence=60, ev=None)).label == "BUY"
    # Drawdown control blocks new entries.
    dd = decide(base(score=80, confidence=80, drawdown_block=True))
    assert dd.label == "NO TRADE" and dd.reasons == ["DRAWDOWN_CONTROL"]


def test_held_buy_more_rules():
    ok = dict(held=True, score=55, confidence=60, price_below_avg_cost=False, add_trigger_met=True, add_count=0)
    d = decide(base(**ok))
    assert d.label == "BUY MORE" and d.rule_id == "R-17"
    assert decide(base(**{**ok, "score": 54.99})).label == "HOLD"
    assert decide(base(**{**ok, "score": 54.99})).reasons == ["CONVICTION_NOT_ENOUGH_TO_ADD"]
    below = decide(base(**{**ok, "score": 65, "confidence": 68, "price_below_avg_cost": True}))
    assert below.label == "HOLD" and below.reasons == ["ADD_BELOW_AVERAGE_COST"]
    assert decide(base(**{**ok, "add_count": 2})).reasons == ["ADD_LIMIT_REACHED"]
    assert decide(base(**{**ok, "add_trigger_met": False})).reasons == ["ADD_NO_TRIGGER"]
    assert decide(base(**{**ok, "event_wait": True})).reasons == ["EVENT_WAIT"]
    assert decide(base(**{**ok, "add_rr_ok": False})).reasons == ["POOR_RR"]
    assert decide(base(**{**ok, "risk_plan_ok": False})).label == "HOLD"
    assert decide(base(**{**ok, "add_limits_ok": False})).reasons == ["ADD_BLOCKED_BY_LIMIT"]
    assert decide(base(**{**ok, "ev": -0.1})).reasons == ["NEGATIVE_EXPECTED_VALUE"]
    assert decide(base(**{**ok, "stress_ev": -0.1})).reasons == ["NEGATIVE_EV_UNDER_STRESS"]
    assert decide(base(**{**ok, "drawdown_block": True})).reasons == ["DRAWDOWN_CONTROL"]


def test_crypto_thresholds_are_five_points_higher():
    stock = decide(base(market="IN_STOCK", score=42, confidence=58))
    crypto = decide(base(market="CRYPTO", score=42, confidence=58))
    assert stock.label == "BUY"
    assert crypto.label == "WATCHLIST"  # C_buy for crypto is 60
    assert crypto.reasons == ["LOW_CONFIDENCE"]
    crypto_ok = decide(base(market="CRYPTO", score=42, confidence=60))
    assert crypto_ok.label == "BUY"
    held_crypto = decide(base(market="CRYPTO", held=True, score=60, confidence=64))
    assert held_crypto.label == "HOLD"
    assert decide(base(market="CRYPTO", held=True, score=60, confidence=65)).label == "BUY MORE"


def test_every_decision_stores_rule_and_reasons():
    for inp in (
        base(data_status="DATA_STALE"),
        base(suitability_fail="LOW_LIQUIDITY"),
        base(stop_hit=True, held=True),
        base(score=0),
        base(score=80, confidence=80),
        base(held=True, score=80, confidence=80),
    ):
        d = decide(inp)
        assert d.rule_id.startswith("R-")
        assert len(d.reasons) >= 1


def test_explanation_is_plain_and_uses_record_numbers():
    d = decide(base(score=60, confidence=62))
    record = {
        "score": 60.0,
        "confidence": 62.0,
        "coverage": 0.25,
        "entry": "500",
        "stop": "470",
        "target_1": "545",
        "target_2": "560",
        "rr_primary": "2.0",
        "max_loss": "516.98",
        "break_even_pct": "36.18",
        "currency": "INR",
        "probability": None,
        "ev": None,
        "as_of": "2026-01-01T00:00:00.000Z",
        "invalidation": "A daily close below the stop cancels the idea.",
    }
    out = explanation_record(d, record)
    text = out["text"]
    assert "BUY" in text.split("\n")[0]
    assert "500" in text and "470" in text and "516.98" in text
    assert "36.18%" in text
    assert "not a chance of profit" in text
    assert "not investment advice" in text
    assert "No calibrated probability is shown" in text
    assert out["version"].startswith("explanation-")
    assert find_banned_words(text) == []
    assert "What could go wrong" in text


def test_banned_word_detector():
    assert find_banned_words("This is a guaranteed winner") == ["guaranteed"]
    assert find_banned_words("100% sure shot") == ["100%", "sure shot"]
    assert find_banned_words("risk-free and will rise") == ["risk-free", "will rise"]
    assert find_banned_words("There is uncertainty about costs.") == []
    assert find_banned_words("This is a learning tool.") == []
