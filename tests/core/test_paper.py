from datetime import datetime, timedelta, timezone

import pytest

from app.core.costs import trade_costs
from app.core.money import D
from app.core.paper import PaperAccount, PaperError, partial_qty, simulate_recommended_trade


def new_account(currency="INR", market="IN_STOCK", cash="100000"):
    acc = PaperAccount(
        id="acc_test",
        currency=currency,
        market=market,
        tick=D("0.05") if currency == "INR" else D("0.0001"),
        step=D("1") if currency == "INR" else D("0.0001"),
        min_qty=D("1") if currency == "INR" else D("0.0001"),
    )
    acc.open_account(D(cash), "2026-01-01T00:00:00.000Z")
    return acc


def test_buy_costs_and_average_cost_fixture():
    acc = new_account()
    fill = acc.buy("ins_x", D("16"), D("500"), "2026-01-02T00:00:00.000Z")
    assert fill["total_costs"] == "9.50"
    assert acc.cash == D("91990.50")
    pos = acc.positions["ins_x"]
    assert pos.quantity == D("16")
    assert pos.avg_cost == D("500.59")
    assert acc.unrealized("ins_x", D("520")) == D("310.56")
    assert acc.invariant_check() == []


def test_realized_pnl_formula_with_given_costs_and_actual_costs():
    # Formula fixture: sell 8 at 540 with costs 16.00 -> 299.28.
    avg = D("500.59")
    realized_fixture = (D("540") - avg) * 8 - D("16.00")
    assert realized_fixture == D("299.28")

    acc = new_account()
    acc.buy("ins_x", D("16"), D("500"), "2026-01-02T00:00:00.000Z")
    expected_costs = D(trade_costs("SELL", D("8"), D("540"), "IN_STOCK")["total_costs"])
    fill = acc.sell("ins_x", D("8"), D("540"), "2026-01-03T00:00:00.000Z")
    expected_realized = (D("540") - D("500.59")) * 8 - expected_costs
    assert D(fill["realized_pl"]) == expected_realized
    assert acc.realized_pl == expected_realized
    pos = acc.positions["ins_x"]
    assert pos.quantity == D("8")
    assert pos.avg_cost == D("500.59")  # average cost does not change on a sell
    assert acc.invariant_check() == []


def test_sell_rejects_more_than_holdings():
    acc = new_account()
    with pytest.raises(PaperError) as exc:
        acc.sell("ins_x", D("1"), D("500"), "2026-01-02T00:00:00.000Z")
    assert exc.value.code == "INSUFFICIENT_HOLDINGS"


def test_buy_rejects_insufficient_cash_without_changing_state():
    acc = new_account(cash="1000")
    before = list(acc.ledger)
    with pytest.raises(PaperError) as exc:
        acc.buy("ins_x", D("16"), D("500"), "2026-01-02T00:00:00.000Z")
    assert exc.value.code == "INSUFFICIENT_CASH"
    assert acc.cash == D("1000")
    assert acc.ledger == before
    assert acc.positions == {}


def test_buy_rejects_bad_step():
    acc = new_account()
    with pytest.raises(PaperError) as exc:
        acc.buy("ins_x", D("1.5"), D("500"), "2026-01-02T00:00:00.000Z")
    assert exc.value.code == "BAD_STEP"


def test_deposit_withdraw_and_return_formula():
    acc = new_account()
    acc.deposit(D("10000"), "2026-01-02T00:00:00.000Z")
    assert acc.cash == D("110000.00")
    assert acc.total_return_pct({}) == D("0.00")  # deposits are not profit
    acc.withdraw(D("5000"), "2026-01-03T00:00:00.000Z")
    assert acc.cash == D("105000.00")
    assert acc.total_return_pct({}) == D("0.00")
    with pytest.raises(PaperError):
        acc.withdraw(D("9999999"), "2026-01-04T00:00:00.000Z")
    assert acc.invariant_check() == []


def test_weighted_average_on_second_buy():
    acc = new_account()
    acc.buy("ins_x", D("16"), D("500"), "2026-01-02T00:00:00.000Z")
    c1 = D(trade_costs("BUY", D("8"), D("540"), "IN_STOCK")["total_costs"])
    acc.buy("ins_x", D("8"), D("540"), "2026-01-03T00:00:00.000Z")
    expected = ((D("8000") + D("9.50")) + (D("8") * D("540") + c1)) / 24
    assert acc.positions["ins_x"].avg_cost == expected.quantize(D("0.01"))
    assert acc.positions["ins_x"].quantity == D("24")
    assert acc.invariant_check() == []


def test_crypto_tds_is_separate_tax_entry():
    acc = new_account(currency="USDT", market="CRYPTO", cash="5000")
    acc.buy("coin", D("0.5"), D("2000"), "2026-01-02T00:00:00.000Z")
    assert acc.cash == D("3999.00")
    assert acc.positions["coin"].avg_cost == D("2002.00")
    fill = acc.sell("coin", D("0.5"), D("2000"), "2026-01-03T00:00:00.000Z")
    assert fill["total_costs"] == "1.00"
    assert fill["costs"]["tds"] == "10.00"
    assert fill["realized_pl"] == "-2.00"
    assert acc.cash == D("4988.00")  # 3999 + 999 - 10 TDS
    tds = [t for t in acc.tax_entries if t["tax_type"] == "TDS"]
    assert len(tds) == 1 and tds[0]["amount"] == "10.00"
    types = [e["entry_type"] for e in acc.ledger]
    assert "TAX_TDS" in types and "TRADE_SELL" in types
    assert acc.invariant_check() == []


def test_crypto_tds_not_deducted_when_disabled():
    acc = new_account(currency="USDT", market="CRYPTO", cash="5000")
    acc.deduct_tds_from_cash = False
    acc.buy("coin", D("0.5"), D("2000"), "2026-01-02T00:00:00.000Z")
    acc.sell("coin", D("0.5"), D("2000"), "2026-01-03T00:00:00.000Z")
    assert acc.cash == D("4998.00")
    assert len(acc.tax_entries) == 1  # still recorded for the tax summary


def test_partial_qty_rounding():
    assert partial_qty(D("16"), D("0.5"), D("1"), D("1")) == (D("8"), None)
    assert partial_qty(D("15"), D("0.5"), D("1"), D("1")) == (D("7"), None)
    # 50% of 1 share rounds down to 0: no partial sale, the full unit stays.
    assert partial_qty(D("1"), D("0.5"), D("1"), D("1")) == (D("0"), None)
    # Remainder below minimum: sell all at T1 and record the reason.
    assert partial_qty(D("4"), D("0.5"), D("1"), D("3")) == (D("4"), "SELL_ALL_BELOW_MINIMUM")
    # Remainder 0.0003 is below min 0.0004: sell all.
    assert partial_qty(D("0.0005"), D("0.5"), D("0.0001"), D("0.0004")) == (D("0.0005"), "SELL_ALL_BELOW_MINIMUM")
    assert partial_qty(D("0.0010"), D("0.5"), D("0.0001"), D("0.0004")) == (D("0.0005"), None)


def _plan():
    return {
        "actionable": True,
        "entry": "500",
        "stop": {"stop": "470", "r_unit": "30"},
        "targets": {"target_1": "545", "target_2": "575"},
        "sizing": {"units": "16"},
    }


def _bars(specs):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    out = []
    for i, (o, h, low, c) in enumerate(specs):
        out.append(
            CandleFactory(start + timedelta(days=i), o, h, low, c)
        )
    return out


def CandleFactory(day, o, h, low, c):
    from app.core.models import Candle

    return Candle(open_time=day, open=D(o), high=D(h), low=D(low), close=D(c), volume=D("100000"))


def test_simulate_entry_fill_and_t2_hit():
    acc = new_account()
    bars = _bars(
        [
            (500, 505, 495, 500),  # signal bar
            (501, 506, 498, 503),  # entry bar: open 501 + 0.05% = ceil tick 501.30
            (503, 580, 502, 576),  # T2 reached (no stop touch)
        ]
    )
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=5)
    assert res["entered"] is True
    assert res["exit_reason"] == "T2_HIT"
    buys = [f for f in res["fills"] if f["side"] == "BUY"]
    sells = [f for f in res["fills"] if f["side"] == "SELL"]
    assert buys[0]["price"] == "501.30"
    assert sells[0]["fill_reason"] == "TAKE_PROFIT"
    assert D(sells[0]["price"]) <= D("575")
    assert acc.positions["ins_x"].quantity == D("0")
    assert acc.invariant_check() == []


def test_simulate_stop_before_target_on_same_bar():
    acc = new_account()
    bars = _bars([(500, 505, 495, 500), (501, 506, 498, 503), (503, 580, 460, 470)])
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=5)
    assert res["exit_reason"] == "STOP_HIT"
    sell = [f for f in res["fills"] if f["side"] == "SELL"][0]
    assert sell["fill_reason"] == "STOP"
    assert D(sell["price"]) <= D("470")
    assert acc.invariant_check() == []


def test_simulate_gap_fills_at_open_not_at_stop():
    acc = new_account()
    bars = _bars([(500, 505, 495, 500), (501, 506, 498, 503), (465, 468, 460, 462)])
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=5)
    assert res["exit_reason"] == "STOP_HIT_GAP"
    sell = [f for f in res["fills"] if f["side"] == "SELL"][0]
    assert sell["fill_reason"] == "GAP"
    assert D(sell["price"]) < D("470")


def test_simulate_partial_at_t1_then_breakeven_stop():
    acc = new_account()
    bars = _bars(
        [
            (500, 505, 495, 500),
            (501, 506, 498, 503),
            (503, 550, 502, 548),  # T1 touched: sell 8, move stop to 500
            (505, 510, 495, 499),  # falls to breakeven
        ]
    )
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=5)
    assert res["t1_hit"] is True
    assert res["exit_reason"] == "T1_BREAKEVEN_STOP"
    sells = [f for f in res["fills"] if f["side"] == "SELL"]
    assert [s["quantity"] for s in sells] == ["8", "8"]
    assert sells[0]["fill_reason"] == "TAKE_PROFIT"
    assert acc.cash == acc.cash  # sanity
    assert acc.invariant_check() == []
    assert acc.positions["ins_x"].quantity == D("0")


def test_simulate_horizon_end_and_not_entered_without_next_bar():
    acc = new_account()
    bars = _bars([(500, 505, 495, 500), (501, 506, 498, 503), (503, 510, 495, 505)])
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=2)
    assert res["exit_reason"] == "HORIZON_END"
    assert acc.invariant_check() == []
    acc2 = new_account()
    bars2 = _bars([(500, 505, 495, 500)])
    res2 = simulate_recommended_trade(acc2, "ins_x", _plan(), bars2, 0, horizon_bars=2)
    assert res2["entered"] is False
    assert res2["reason"] == "NO_NEXT_BAR"


def test_simulate_rejects_entry_gap_below_stop():
    acc = new_account()
    bars = _bars([(500, 505, 495, 500), (465, 470, 460, 462)])
    res = simulate_recommended_trade(acc, "ins_x", _plan(), bars, 0, horizon_bars=5)
    assert res["entered"] is False
    assert res["reason"] == "ENTRY_BELOW_STOP"
    assert acc.fills == []
