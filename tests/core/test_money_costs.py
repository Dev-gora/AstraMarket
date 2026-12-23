from decimal import Decimal

import pytest

from app.core import costs
from app.core.money import D, MoneyError, ceil_to_tick, floor_to_step, floor_to_tick, round2


def test_decimal_rejects_float_and_accepts_strings():
    with pytest.raises(MoneyError):
        D(1.5)
    assert D("1.50") == Decimal("1.50")
    assert D(3) == Decimal("3")
    with pytest.raises(MoneyError):
        D("NaN")


def test_rounding_helpers():
    assert round2(D("10.005")) == D("10.01")
    assert round2(D("10.004")) == D("10.00")
    assert floor_to_step(D("0.83339"), D("0.0001")) == D("0.8333")
    assert floor_to_tick(D("470.07"), D("0.05")) == D("470.05")
    assert floor_to_tick(D("470.08"), D("0.05")) == D("470.05")
    assert ceil_to_tick(D("500.001"), D("0.05")) == D("500.05")


def test_stock_buy_costs_golden_fixture():
    """PAPER spec 8.3: buy 16 x 500 -> 9.50 buy costs; average cost 500.59."""
    c = costs.trade_costs("BUY", D("16"), D("500"), "IN_STOCK")
    assert c["total_costs"] == "9.50"
    assert c["brokerage"] == "0.00"
    assert c["stt"] == "8.00"
    assert c["exchange"] == "0.24"
    assert c["sebi"] == "0.01"
    assert c["stamp"] == "1.20"
    assert c["gst"] == "0.05"  # 18% x (0.24 + 0.01) = 0.045 -> 0.05 (half up)
    assert c["dp"] == "0.00"
    parts = sum(
        D(c[k]) for k in ("brokerage", "stt", "exchange", "sebi", "stamp", "gst", "dp", "dp_gst", "exchange_fee", "other")
    )
    assert parts == D(c["total_costs"])
    avg = round2((D("8000") + D(c["total_costs"])) / 16)
    assert avg == D("500.59")


def test_stock_sell_costs_golden_fixture_includes_dp():
    """PAPER spec 8.3: sell 16 x 545 -> 24.97 including DP 13.50 + GST 2.43."""
    c = costs.trade_costs("SELL", D("16"), D("545"), "IN_STOCK")
    assert c["stt"] == "8.72"
    assert c["exchange"] == "0.26"
    assert c["sebi"] == "0.01"
    assert c["stamp"] == "0.00"
    assert c["gst"] == "0.05"
    assert c["dp"] == "13.50"
    assert c["dp_gst"] == "2.43"
    assert c["total_costs"] == "24.97"
    without_dp = costs.trade_costs("SELL", D("16"), D("545"), "IN_STOCK", include_dp=False)
    assert without_dp["total_costs"] == "9.04"
    assert D(without_dp["total_costs"]) < D(c["total_costs"])


def test_gst_applies_only_to_brokerage_exchange_sebi():
    c = costs.trade_costs("BUY", D("16"), D("500"), "IN_STOCK")
    base = D(c["brokerage"]) + D(c["exchange"]) + D(c["sebi"])
    expected = round2(base * D("18") / D("100"))
    assert D(c["gst"]) == expected
    # Stamp duty and STT are not in the GST base.
    assert D(c["gst"]) < round2(D(c["stt"]) * D("0.18"))


def test_dp_charge_appears_only_on_sell_side():
    buy = costs.trade_costs("BUY", D("10"), D("100"), "IN_STOCK")
    sell = costs.trade_costs("SELL", D("10"), D("100"), "IN_STOCK")
    assert buy["dp"] == "0.00"
    assert D(sell["dp"]) == D("13.50")


def test_round_trip_statutory_cost_matches_fixture():
    rt = costs.round_trip_cost(D("16"), D("500"), D("545"), "IN_STOCK")
    assert rt["total_statutory"] == "34.47"
    assert rt["preset"] == "india_equity_delivery_v1"
    assert rt["buy"]["total_costs"] == "9.50"
    assert rt["sell"]["total_costs"] == "24.97"
    assert D(rt["total_slippage"]) > 0


def test_crypto_costs_keep_tds_separate():
    c = costs.trade_costs("SELL", D("0.5"), D("2000"), "CRYPTO")
    assert c["exchange_fee"] == "1.00"
    assert c["tds"] == "10.00"
    assert c["total_costs"] == "1.00"  # TDS is a tax entry, not a trading cost
    assert c["currency"] == "USDT"
    buy = costs.trade_costs("BUY", D("0.5"), D("2000"), "CRYPTO")
    assert buy["tds"] == "0.00"
    assert buy["exchange_fee"] == "1.00"


def test_costs_reject_bad_inputs():
    with pytest.raises(ValueError):
        costs.trade_costs("HOLD", D("1"), D("100"), "IN_STOCK")
    with pytest.raises(ValueError):
        costs.trade_costs("BUY", D("0"), D("100"), "IN_STOCK")
    with pytest.raises(ValueError):
        costs.cost_in_r(D("10"), D("0"), D("30"))
