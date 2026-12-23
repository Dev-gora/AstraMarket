
import pytest

from app.core import risk
from app.core.risk import (
    PlanConfig,
    build_plan,
    check_limits,
    drawdown_level,
    drawdown_pct,
    gap_stress,
    largest_valid_units,
    position_size,
    rr_metrics,
    select_stop,
    select_targets,
)
from app.core.money import D


# ---------------------------------------------------------------- stops


def test_structure_close_vs_atr_stop_wider_wins():
    """AC-ST-01: structure 0.3 ATR away, ATR stop 2.0 ATR away -> ATR stop."""
    entry, atr = D("500"), D("15")
    structure = entry - D("4.5")  # 0.3 ATR
    result = select_stop(entry, atr, structure, "IN_STOCK")
    assert result["actionable"] is True
    assert result["method"] == "ATR"
    assert D(result["stop"]) == D("470.00")
    assert result["candidates"]["structure"] == "485.00"  # moved to 1 ATR noise floor


def test_structure_stop_wider_than_atr_is_chosen():
    entry, atr = D("500"), D("5")
    structure = D("475")  # 5 ATR away, wider than 2 ATR
    result = select_stop(entry, atr, structure, "IN_STOCK")
    assert result["method"] == "STRUCTURE"
    assert D(result["stop"]) == D("475.00")


def test_atr_stop_wider_than_percent_cap_uses_cap():
    """AC-ST-02: ATR 12% away for a stock (cap 8%) -> 8% cap."""
    result = select_stop(D("500"), D("30"), None, "IN_STOCK")
    assert result["actionable"] is True
    assert result["method"] == "PERCENT_CAP"
    assert D(result["stop"]) == D("460.00")


def test_one_atr_wider_than_cap_is_not_actionable():
    """AC-ST-03: 1 ATR wider than 8% cap -> WATCHLIST reason STOP_TOO_WIDE_FOR_SAFE_SIZE."""
    result = select_stop(D("500"), D("50"), None, "IN_STOCK")
    assert result["actionable"] is False
    assert result["reason"] == "STOP_TOO_WIDE_FOR_SAFE_SIZE"


def test_structure_unavailable_uses_atr():
    result = select_stop(D("500"), D("15"), None, "IN_STOCK")
    assert result["method"] == "ATR"
    assert result["structure_reason"] == "unavailable"


def test_stop_rounds_down_to_tick_and_stays_below_entry():
    result = select_stop(D("500.07"), D("15.03"), None, "IN_STOCK", tick=D("0.05"))
    stop = D(result["stop"])
    assert stop < D("500.07")
    assert (stop / D("0.05")) == (stop / D("0.05")).to_integral_value()
    raw = D("500.07") - D("2.0") * D("15.03")
    assert stop <= raw


def test_crypto_uses_wider_atr_and_cap():
    stock = select_stop(D("100"), D("3"), None, "IN_STOCK")
    crypto = select_stop(D("100"), D("3"), None, "CRYPTO", tick=D("0.0001"))
    assert D(stock["stop"]) == D("94.00")
    assert D(crypto["stop"]) == D("92.5000")  # 2.5 x ATR


# ---------------------------------------------------------------- targets


def test_targets_without_structure_are_r_multiples():
    t = select_targets(D("500"), D("470"), None)
    assert D(t["target_1"]) == D("545.00")  # 1.5R
    assert D(t["target_2"]) == D("560.00")  # 2.0R
    assert t["t1_source"] == "R_MULTIPLE"
    assert t["rr_primary"] == "2.0"


def test_resistance_below_1_5r_is_skipped():
    t = select_targets(D("500"), D("470"), [D("539")])  # 1.3R
    assert D(t["target_1"]) == D("545.00")
    assert t["t1_source"] == "R_MULTIPLE"


def test_structure_can_raise_targets_and_is_capped_at_4r():
    t = select_targets(D("500"), D("470"), [D("560"), D("600")])
    assert t["t1_source"] == "STRUCTURE"
    assert D(t["target_1"]) == D("560.00")
    assert D(t["target_2"]) == D("600.00")
    assert t["t2_justification"] == "STRUCTURE_ABOVE_3R"
    too_far = select_targets(D("500"), D("470"), [D("700")])
    assert D(too_far["target_2"]) <= D("620.00")  # 4R maximum
    assert "4R" in (too_far["t2_justification"] or "")


def test_targets_round_down_to_tick():
    t = select_targets(D("100.07"), D("90.01"), None, tick=D("0.05"))
    for key in ("target_1", "target_2"):
        v = D(t[key])
        assert (v / D("0.05")) == (v / D("0.05")).to_integral_value()
        assert v > D("100.07")


# ---------------------------------------------------------------- R:R and EV


def test_rr_primary_fixture():
    """Entry 500, stop 470, T2 575 -> R 30, rr 2.5; T1 545 -> rr 1.5."""
    m = rr_metrics(D("500"), D("470"), D("545"), D("575"), D("16"))
    assert m["r_unit"] == "30.00"
    assert m["rr_t1"] == "1.5"
    assert m["rr_primary"] == "2.5"
    assert D(m["net_rr_primary"]) < D(m["rr_primary"])
    assert D(m["c_r"]) > 0


def test_break_even_and_expected_value_formulas():
    p_be = risk.break_even_win_rate(D("2.5"), D("0.079"))
    assert abs(float(p_be) - 0.3083) < 0.001
    assert risk.expected_value(None, D("2.5"), D("0.079")) is None
    ev = risk.expected_value(D("0.41"), D("2.5"), D("0.079"))
    assert abs(float(ev) - 0.356) < 0.001
    stress = risk.expected_value(D("0.41"), D("2.5"), D("0.158"))
    assert stress < ev
    with pytest.raises(ValueError):
        risk.expected_value(D("1.2"), D("2.0"), D("0.05"))


# ---------------------------------------------------------------- sizing


def test_sizing_golden_stock_example():
    s = position_size(D("100000"), D("0.5"), D("500"), D("470"))
    assert s["actionable"] is True
    assert s["units"] == "16"
    assert s["entry_value"] == "8000.00"
    assert s["planned_loss_at_stop"] == "480.00"
    assert D(s["max_loss_at_stop"]) > D("480")
    assert s["risk_budget"] == "500.00"
    assert s["adjustments"] == []


def test_sizing_with_costs_in_budget_gives_15_units():
    s = position_size(D("100000"), D("0.5"), D("500"), D("470"), include_costs_in_budget=True)
    assert s["units"] == "15"
    assert s["include_costs_in_budget"] is True


def test_sizing_crypto_step():
    s = position_size(D("1000"), D("0.5"), D("100"), D("94"), market="CRYPTO", step=D("0.0001"), min_qty=D("0.0001"))
    assert s["units"] == "0.8333"
    s2 = position_size(
        D("1000"), D("0.5"), D("100"), D("94"), market="CRYPTO", step=D("0.0001"), min_qty=D("0.0001"), include_costs_in_budget=True
    )
    # Costs in budget always reduce units; the exact value follows the shared cost function.
    assert D(s2["units"]) <= D("0.8333")
    assert D(s2["units"]) > 0


def test_single_name_cap_reduces_units_and_records_reason():
    # Large risk budget; the 20% single-name cap (20,000 value + buy costs) binds.
    s = position_size(D("100000"), D("50"), D("10"), D("9"), single_cap_pct=D("20"))
    assert s["units"] == "1997"
    assert D(s["entry_value"]) + D(s["buy_costs"]) <= D("20000")
    assert D(s["entry_value"]) + D(s["buy_costs"]) > D("19990")
    assert any(a["limit"] == "SINGLE_NAME_CAP" for a in s["adjustments"])


def test_available_cash_and_heat_caps():
    s = position_size(D("100000"), D("0.5"), D("500"), D("470"), deployable_cash=D("4000"))
    assert s["units"] == "7"  # 7 * 500 + costs <= 4000
    assert any(a["limit"] == "AVAILABLE_CASH" for a in s["adjustments"])
    partial = position_size(D("100000"), D("1"), D("500"), D("470"), current_open_risk=D("5900"), heat_cap_pct=D("6"))
    assert partial["actionable"] is True and partial["units"] == "3"  # only 100 of heat room is left
    heat = position_size(D("100000"), D("1"), D("500"), D("470"), current_open_risk=D("6000"), heat_cap_pct=D("6"))
    assert heat["actionable"] is False
    assert heat["reason"] == "LIMIT_BLOCKED"
    assert any(a["limit"] == "PORTFOLIO_HEAT" for a in heat["adjustments"])


def test_no_capital_is_not_actionable():
    s = position_size(D("0"), D("0.5"), D("500"), D("470"))
    assert s["actionable"] is False
    assert s["reason"] == "CAPITAL_NOT_SET"


def test_probability_never_affects_sizing_or_targets():
    cfg = PlanConfig(capital=D("100000"), risk_pct=D("0.5"))
    a = build_plan(D("500"), D("15"), cfg, probability=None)
    b = build_plan(D("500"), D("15"), cfg, probability=D("0.99"))
    c = build_plan(D("500"), D("15"), cfg, probability=D("0.01"))
    assert a["sizing"] == b["sizing"] == c["sizing"]
    assert a["stop"] == b["stop"] == c["stop"]
    assert a["targets"] == b["targets"] == c["targets"]
    assert a["ev"] is None
    assert b["ev"] is not None and c["ev"] is not None
    assert D(b["ev"]) > D(c["ev"])


def test_build_plan_invalid_stop_propagates_reason():
    cfg = PlanConfig(capital=D("100000"), risk_pct=D("0.5"))
    plan = build_plan(D("500"), D("60"), cfg)
    assert plan["actionable"] is False
    assert plan["reason"] == "STOP_TOO_WIDE_FOR_SAFE_SIZE"


# ---------------------------------------------------------------- gap stress


def test_gap_stress_matches_reference_within_tolerance():
    """16 units, entry 500, stop 470, -4% gap, 2x slippage -> about 1.7R and about 823."""
    g = gap_stress(D("16"), D("500"), D("470"))
    assert abs(float(g["assumed_open"]) - 451.2) < 0.01
    assert abs(float(g["total_loss"]) - 823) < 2.5
    assert abs(float(g["r_multiple"]) - 1.7) < 0.05
    assert D(g["total_loss"]) > D("480")
    assert D(g["assumed_fill"]) < D(g["assumed_open"])


# ---------------------------------------------------------------- limits and drawdown


def test_check_limits_reports_excess_and_suggested_size():
    res = check_limits(D("30"), D("1000"), D("100000"), existing_value=D("15000"), sector="Tech", planned_risk=D("300"))
    assert res["pass"] is False
    single = next(c for c in res["checks"] if c["limit"] == "SINGLE_NAME_CAP")
    assert single["pass"] is False
    assert D(single["excess"]) == D("25000.00")
    suggested = largest_valid_units(D("100000"), D("1000"), existing_value=D("15000"))
    assert suggested == 5  # 15000 + 5*1000 = 20000 exactly at the 20% cap


def test_drawdown_controls_and_hysteresis():
    assert drawdown_pct(D("110000"), D("99000")) == D("10.00")
    assert drawdown_level(D("100000"), D("97000"))["level"] == "NONE"
    assert drawdown_level(D("100000"), D("95000"))["level"] == "DERISK"
    assert drawdown_level(D("100000"), D("95000"))["risk_multiplier"] == "0.5"
    assert drawdown_level(D("100000"), D("90000"))["level"] == "PAUSE"
    assert drawdown_level(D("100000"), D("90000"))["new_entries_blocked"] is True
    hard = drawdown_level(D("100000"), D("85000"))
    assert hard["level"] == "HARD_PAUSE"
    assert hard["existing_positions_action"] == "NONE"
    assert hard["buy_more_blocked"] is True
    # Hysteresis: at 6% drawdown a PAUSE control stays until drawdown falls below half of 10%.
    held = drawdown_level(D("100000"), D("94000"), current_level="PAUSE")
    assert held["level"] == "PAUSE"
    assert held["hysteresis"] == "HELD_BY_HYSTERESIS"
    lifted = drawdown_level(D("100000"), D("95100"), current_level="PAUSE")
    assert lifted["level"] == "NONE"


def test_largest_valid_units_respects_crypto_total_cap():
    units = largest_valid_units(
        D("1000"), D("100"), market="CRYPTO", step=D("0.0001"), crypto_value=D("100"), single_cap_pct=D("20")
    )
    assert D(units) == D("1.5000")  # 25% of 1000 = 250; 150 room left
