"""Backtest kernel using the shared analysis, risk, and paper execution modules.

Version: backtest-1.0.0

No look-ahead:
- A signal at bar i uses candles[0..i] only.
- Entry happens at the open of bar i+1.
- Stops and targets are checked from bar i+2 onward with the same-bar stop-first rule.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Sequence

from .analysis import WARMUP_BARS, analyse_candles
from .models import Candle, Instrument
from .money import D, ZERO, round2
from .paper import PaperAccount, simulate_recommended_trade

BACKTEST_VERSION = "backtest-1.0.0"


def _metrics(equity: list[Decimal], initial: Decimal, trades: list[dict[str, Any]], buy_hold_pct: float) -> dict[str, Any]:
    final = equity[-1] if equity else initial
    peak = equity[0] if equity else initial
    max_dd = Decimal("0")
    for value in equity:
        if value > peak:
            peak = value
        if peak > 0:
            dd = (peak - value) / peak * Decimal("100")
            if dd > max_dd:
                max_dd = dd
    total_return = (final - initial) / initial * Decimal("100") if initial > 0 else ZERO
    wins = [t for t in trades if D(t["pnl"]) > 0]
    losses = [t for t in trades if D(t["pnl"]) <= 0]
    gross_profit = sum((D(t["pnl"]) for t in wins), ZERO)
    gross_loss = -sum((D(t["pnl"]) for t in losses), ZERO)
    profit_factor = str(round2(gross_profit / gross_loss)) if gross_loss > 0 else None
    bars = len(equity)
    cagr = None
    if bars > 0 and final > 0 and initial > 0:
        years = bars / 252.0
        if years > 0:
            try:
                cagr = round(((float(final) / float(initial)) ** (1.0 / years) - 1.0) * 100.0, 2)
            except (OverflowError, ValueError):
                cagr = None
    return {
        "version": BACKTEST_VERSION,
        "initial_cash": str(round2(initial)),
        "final_equity": str(round2(final)),
        "total_return_pct": str(round2(total_return)),
        "buy_hold_return_pct": str(round(buy_hold_pct, 2)),
        "max_drawdown_pct": str(round2(max_dd)),
        "cagr_pct": cagr,
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": str(round2(Decimal(len(wins)) / Decimal(len(trades)) * 100)) if trades else None,
        "profit_factor": profit_factor,
        "avg_trade_r": (
            str(round(sum((D(t["r_multiple"]) for t in trades if t["r_multiple"] is not None), ZERO) / len(trades), 3))
            if trades
            else None
        ),
        "total_costs_paid": str(round2(sum((D(t["costs_paid"]) for t in trades), ZERO))),
        "total_slippage": str(round2(sum((D(t["slippage_paid"]) for t in trades), ZERO))),
        "note": "Simulated results on stored data only. Past simulated results do not predict future results.",
    }


def run_backtest(
    instrument: Instrument,
    candles: Sequence[Candle],
    settings: dict[str, Any],
    *,
    horizon_bars: int | None = None,
    initial_cash: Decimal | None = None,
    start_index: int = WARMUP_BARS,
) -> dict[str, Any]:
    """Run a long-only, one-position-at-a-time backtest with the BUY decision."""
    is_crypto = instrument.market == "CRYPTO"
    if horizon_bars is None:
        horizons = settings.get("horizons", {})
        horizon_bars = (
            horizons.get("crypto", {}).get("short_days", 5)
            if is_crypto
            else horizons.get("stock", {}).get("swing_days", 10)
        )
    risk_settings = settings.get("risk", {})
    if initial_cash is None:
        initial_cash = D(risk_settings.get("capital_usdt" if is_crypto else "capital_inr", "1000" if is_crypto else "100000"))
    currency = "USDT" if is_crypto else "INR"

    account = PaperAccount(
        id="backtest",
        currency=currency,
        market=instrument.market,
        tick=instrument.tick_size,
        step=instrument.qty_step,
        min_qty=instrument.min_qty,
    )
    n = len(candles)
    if n <= start_index + 2:
        return {
            "status": "INSUFFICIENT_DATA",
            "metrics": None,
            "trades": [],
            "equity_curve": [],
            "signal_count": 0,
        }
    account.open_account(initial_cash, candles[0].open_time.isoformat())
    trades: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    signal_count = 0
    buy_hold_pct = (float(candles[-1].close) - float(candles[start_index].close)) / float(candles[start_index].close) * 100.0
    i = start_index
    last_equity = initial_cash
    # Bar-by-bar equity, filling gaps between trades.
    bar_equity: dict[int, Decimal] = {}

    while i < n - 1:
        record = analyse_candles(instrument, candles[: i + 1], settings, as_of=candles[i].open_time.isoformat(), held=False)
        if record.get("label") == "BUY" and record.get("risk_plan", {}).get("actionable"):
            signal_count += 1
            fills_before = len(account.fills)
            result = simulate_recommended_trade(
                account,
                instrument.id,
                record["risk_plan"],
                candles,
                i,
                horizon_bars=int(horizon_bars),
            )
            if result["entered"]:
                new_fills = account.fills[fills_before:]
                buys = [f for f in new_fills if f["side"] == "BUY"]
                sells = [f for f in new_fills if f["side"] == "SELL"]
                buy_amt = sum((D(f["quantity"]) * D(f["price"]) + D(f["total_costs"]) for f in buys), ZERO)
                sell_amt = sum((D(f["quantity"]) * D(f["price"]) - D(f["total_costs"]) for f in sells), ZERO)
                pnl = sell_amt - buy_amt
                initial_risk = D(result["initial_risk"])
                r_mult = (pnl / initial_risk) if initial_risk > 0 else None
                exit_index = result["exit_index"] if result["exit_index"] is not None else n - 1
                trades.append(
                    {
                        "entry_bar": i + 1,
                        "entry_time": new_fills[0]["fill_bar_time"],
                        "exit_time": sells[-1]["fill_bar_time"] if sells else None,
                        "entry_price": result["entry_price"],
                        "units": result["units"],
                        "exit_reason": result["exit_reason"],
                        "exit_prices": [f["price"] for f in sells],
                        "pnl": str(round2(pnl)),
                        "r_multiple": str(round(r_mult, 3)) if r_mult is not None else None,
                        "costs_paid": str(
                            round2(sum((D(f["total_costs"]) for f in new_fills), ZERO))
                        ),
                        "slippage_paid": str(
                            round2(sum((D(f["slippage"]) for f in new_fills), ZERO))
                        ),
                        "label": record["label"],
                    }
                )
                # Mark equity on each bar from entry to exit using the close.
                for b in range(i + 1, min(exit_index, n - 1) + 1):
                    mark = candles[b].close
                    eq = account.cash
                    for pos in account.positions.values():
                        if pos.quantity > 0:
                            eq += pos.quantity * mark
                    bar_equity[b] = eq
                i = exit_index + 1
                last_equity = account.cash
                continue
        i += 1

    final_equity = account.cash
    equity_series: list[Decimal] = []
    for b in range(start_index, n):
        eq = bar_equity.get(b)
        if eq is None:
            eq = final_equity if b > (trades[-1]["entry_bar"] if trades else n) else last_equity
        equity_series.append(eq)
        equity_curve.append({"bar": b, "time": candles[b].open_time.isoformat(), "equity": str(round2(eq))})
    if trades:
        # Ensure the end of the curve reflects the final cash position.
        equity_series[-1] = final_equity
        equity_curve[-1]["equity"] = str(round2(final_equity))
    metrics = _metrics(equity_series, initial_cash, trades, buy_hold_pct)
    return {
        "status": "OK",
        "instrument_id": instrument.id,
        "horizon_bars": int(horizon_bars),
        "bars_tested": n - start_index,
        "signal_count": signal_count,
        "metrics": metrics,
        "trades": trades,
        "equity_curve": equity_curve,
        "account_invariants": account.invariant_check(),
        "warnings": [
            "Results come from stored historical bars. They are simulated, not real trades.",
            "Only technical data was available. This test does not show how news or company data would change results.",
        ],
    }
