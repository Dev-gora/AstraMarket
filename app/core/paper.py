"""Paper trading engine (pure, simulated only).

There is no broker client in this module and no real-order code path.
All cash movements are append-only ledger entries. Positions are derived from fills.

Version: paper-1.0.0
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Sequence

from .costs import CostPreset, preset_for, trade_costs
from .models import Candle
from .money import D, ZERO, ceil_to_tick, floor_to_step, floor_to_tick, round2

PAPER_VERSION = "paper-1.0.0"
HUNDRED = Decimal("100")


class PaperError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass
class Position:
    instrument_id: str
    quantity: Decimal = ZERO
    avg_cost: Decimal = ZERO
    realized_pl: Decimal = ZERO
    working_stop: Decimal | None = None
    target_1: Decimal | None = None
    target_2: Decimal | None = None
    initial_risk: Decimal | None = None
    linked_prediction_id: str | None = None


@dataclass
class PaperAccount:
    id: str
    currency: str
    market: str  # IN_STOCK or CRYPTO
    tick: Decimal = Decimal("0.05")
    step: Decimal = Decimal("1")
    min_qty: Decimal = Decimal("1")
    preset: CostPreset | None = None
    cash: Decimal = ZERO
    positions: dict[str, Position] = field(default_factory=dict)
    ledger: list[dict[str, Any]] = field(default_factory=list)
    fills: list[dict[str, Any]] = field(default_factory=list)
    tax_entries: list[dict[str, Any]] = field(default_factory=list)
    realized_pl: Decimal = ZERO
    deduct_tds_from_cash: bool = True
    starting_cash: Decimal = ZERO
    deposits_total: Decimal = ZERO
    withdrawals_total: Decimal = ZERO
    _seq: int = 0

    def __post_init__(self) -> None:
        if self.preset is None:
            self.preset = preset_for(self.market)

    # ------------------------------------------------------------ ledger helpers
    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self.id}_{self._seq:06d}"

    def _post(self, entry_type: str, amount: Decimal, at: str, note: str = "", linked_fill_id: str | None = None) -> None:
        if amount == 0:
            raise PaperError("ZERO_ENTRY", "A ledger entry must not be zero")
        self.ledger.append(
            {
                "id": self._next_id("led"),
                "account_id": self.id,
                "entry_type": entry_type,
                "amount": str(amount),
                "currency": self.currency,
                "linked_fill_id": linked_fill_id,
                "note": note,
                "occurred_at": at,
            }
        )
        self.cash += amount

    def open_account(self, amount: Decimal, at: str) -> None:
        amount = D(amount) if not isinstance(amount, Decimal) else amount
        if amount <= 0:
            raise PaperError("BAD_AMOUNT", "Opening cash must be positive")
        if self.ledger:
            raise PaperError("ALREADY_OPEN", "Account already has ledger entries")
        self.starting_cash = amount
        self._post("OPENING", amount, at, "Opening cash")

    def deposit(self, amount: Decimal, at: str) -> None:
        if amount <= 0:
            raise PaperError("BAD_AMOUNT", "Deposit must be positive")
        self.deposits_total += amount
        self._post("DEPOSIT", amount, at, "Paper deposit")

    def withdraw(self, amount: Decimal, at: str) -> None:
        if amount <= 0:
            raise PaperError("BAD_AMOUNT", "Withdrawal must be positive")
        if amount > self.cash:
            raise PaperError("INSUFFICIENT_CASH", "Withdrawal is larger than available paper cash")
        self.withdrawals_total += amount
        self._post("WITHDRAWAL", -amount, at, "Paper withdrawal")

    # ------------------------------------------------------------ trading
    def _fill_costs(self, side: str, qty: Decimal, price: Decimal) -> dict[str, Any]:
        assert self.preset is not None
        return trade_costs(side, qty, price, self.market, self.preset)

    def buy(
        self,
        instrument_id: str,
        qty: Decimal,
        price: Decimal,
        at: str,
        *,
        reason: str = "MARKET",
        bar_time: str | None = None,
        linked_prediction_id: str | None = None,
        stop: Decimal | None = None,
        target_1: Decimal | None = None,
        target_2: Decimal | None = None,
        initial_risk: Decimal | None = None,
    ) -> dict[str, Any]:
        qty, price = D(qty), D(price)
        if qty <= 0 or price <= 0:
            raise PaperError("BAD_ORDER", "Quantity and price must be positive")
        if self.market != "CRYPTO" and qty != floor_to_step(qty, self.step):
            raise PaperError("BAD_STEP", f"Quantity must be a multiple of {self.step}")
        if qty < self.min_qty:
            raise PaperError("TOO_SMALL", f"Quantity is below the minimum of {self.min_qty}")
        costs = self._fill_costs("BUY", qty, price)
        total_costs = D(costs["total_costs"])
        value = qty * price
        required = value + total_costs
        if required > self.cash:
            raise PaperError(
                "INSUFFICIENT_CASH",
                f"This buy needs {round2(required)} {self.currency} but only {round2(self.cash)} is available",
            )
        fill_id = self._next_id("fil")
        self._post("TRADE_BUY", -required, at, f"Buy {qty} at {price}", fill_id)
        pos = self.positions.get(instrument_id)
        if pos is None or pos.quantity == 0:
            pos = Position(instrument_id=instrument_id)
            self.positions[instrument_id] = pos
        new_qty = pos.quantity + qty
        # Average cost includes buy costs and is stored to paise.
        pos.avg_cost = round2((pos.quantity * pos.avg_cost + value + total_costs) / new_qty)
        pos.quantity = new_qty
        if stop is not None:
            pos.working_stop = D(stop)
        if target_1 is not None:
            pos.target_1 = D(target_1)
        if target_2 is not None:
            pos.target_2 = D(target_2)
        if initial_risk is not None:
            pos.initial_risk = D(initial_risk)
        if linked_prediction_id:
            pos.linked_prediction_id = linked_prediction_id
        fill = {
            "id": fill_id,
            "order_id": self._next_id("ord"),
            "account_id": self.id,
            "instrument_id": instrument_id,
            "side": "BUY",
            "quantity": str(qty),
            "price": str(price),
            "slippage": costs["slippage"],
            "costs": costs,
            "total_costs": costs["total_costs"],
            "fill_bar_time": bar_time or at,
            "fill_reason": reason,
            "created_at": at,
        }
        self.fills.append(fill)
        return fill

    def sell(
        self,
        instrument_id: str,
        qty: Decimal,
        price: Decimal,
        at: str,
        *,
        reason: str = "MARKET",
        bar_time: str | None = None,
    ) -> dict[str, Any]:
        qty, price = D(qty), D(price)
        if qty <= 0 or price <= 0:
            raise PaperError("BAD_ORDER", "Quantity and price must be positive")
        pos = self.positions.get(instrument_id)
        if pos is None or qty > pos.quantity:
            raise PaperError("INSUFFICIENT_HOLDINGS", "Sell quantity is larger than holdings. Short selling is not allowed.")
        costs = self._fill_costs("SELL", qty, price)
        total_costs = D(costs["total_costs"])
        value = qty * price
        net_proceeds = value - total_costs
        fill_id = self._next_id("fil")
        self._post("TRADE_SELL", net_proceeds, at, f"Sell {qty} at {price}", fill_id)
        tds = D(costs["tds"])
        if tds > 0:
            self.tax_entries.append(
                {
                    "id": self._next_id("tax"),
                    "account_id": self.id,
                    "tax_type": "TDS",
                    "amount": str(tds),
                    "currency": self.currency,
                    "linked_fill_id": fill_id,
                    "occurred_at": at,
                }
            )
            if self.deduct_tds_from_cash:
                self._post("TAX_TDS", -tds, at, "Crypto TDS on sell", fill_id)
        stt = D(costs["stt"])
        if stt > 0:
            self.tax_entries.append(
                {
                    "id": self._next_id("tax"),
                    "account_id": self.id,
                    "tax_type": "STT",
                    "amount": str(stt),
                    "currency": self.currency,
                    "linked_fill_id": fill_id,
                    "occurred_at": at,
                }
            )
        realized = (price - pos.avg_cost) * qty - total_costs
        pos.realized_pl += realized
        self.realized_pl += realized
        pos.quantity -= qty
        if pos.quantity == 0:
            pos.working_stop = None
        fill = {
            "id": fill_id,
            "order_id": self._next_id("ord"),
            "account_id": self.id,
            "instrument_id": instrument_id,
            "side": "SELL",
            "quantity": str(qty),
            "price": str(price),
            "slippage": costs["slippage"],
            "costs": costs,
            "total_costs": costs["total_costs"],
            "realized_pl": str(round2(realized)),
            "fill_bar_time": bar_time or at,
            "fill_reason": reason,
            "created_at": at,
        }
        self.fills.append(fill)
        return fill

    # ------------------------------------------------------------ views
    def equity(self, marks: dict[str, Decimal]) -> Decimal:
        total = self.cash
        for iid, pos in self.positions.items():
            if pos.quantity > 0:
                total += pos.quantity * D(marks.get(iid, pos.avg_cost))
        return total

    def unrealized(self, instrument_id: str, mark: Decimal) -> Decimal:
        pos = self.positions.get(instrument_id)
        if pos is None or pos.quantity == 0:
            return ZERO
        return (D(mark) - pos.avg_cost) * pos.quantity

    def total_return_pct(self, marks: dict[str, Decimal]) -> Decimal:
        base = self.starting_cash + self.deposits_total
        if base <= 0:
            return ZERO
        return (self.equity(marks) + self.withdrawals_total - self.deposits_total - self.starting_cash) / base * HUNDRED

    def invariant_check(self) -> list[str]:
        """Return a list of invariant violations (empty when healthy)."""
        problems: list[str] = []
        ledger_sum = sum((D(e["amount"]) for e in self.ledger), ZERO)
        if ledger_sum != self.cash:
            problems.append(f"cash {self.cash} != ledger sum {ledger_sum}")
        if self.cash < 0:
            problems.append("cash is negative")
        for iid, pos in self.positions.items():
            if pos.quantity < 0:
                problems.append(f"{iid} has negative quantity")
            bought = sum((D(f["quantity"]) for f in self.fills if f["instrument_id"] == iid and f["side"] == "BUY"), ZERO)
            sold = sum((D(f["quantity"]) for f in self.fills if f["instrument_id"] == iid and f["side"] == "SELL"), ZERO)
            if pos.quantity != bought - sold:
                problems.append(f"{iid} quantity does not match fills")
        realized = sum((D(f.get("realized_pl", "0")) for f in self.fills if f["side"] == "SELL"), ZERO)
        if round2(realized) != round2(self.realized_pl):
            problems.append(f"realized P&L {self.realized_pl} != fill sum {realized}")
        return problems


# ---------------------------------------------------------------- plan simulation


def slippage_price(price: Decimal, bps: Decimal, side: str, tick: Decimal) -> Decimal:
    """Apply modeled slippage to a fill price, rounding against the trader."""
    factor = bps / Decimal("10000")
    if side == "BUY":
        return ceil_to_tick(price * (Decimal("1") + factor), tick)
    return floor_to_tick(price * (Decimal("1") - factor), tick)


def partial_qty(quantity: Decimal, fraction: Decimal, step: Decimal, min_qty: Decimal) -> tuple[Decimal, str | None]:
    """Default partial exit: fraction of units rounded down to step; sell all if remainder is below minimum."""
    part = floor_to_step(quantity * fraction, step)
    remainder = quantity - part
    if part <= 0:
        return ZERO, None
    if remainder > 0 and remainder < min_qty:
        return quantity, "SELL_ALL_BELOW_MINIMUM"
    return part, None


def simulate_recommended_trade(
    account: PaperAccount,
    instrument_id: str,
    plan: dict[str, Any],
    candles: Sequence[Candle],
    signal_index: int,
    *,
    horizon_bars: int,
    entry_bps: Decimal | None = None,
) -> dict[str, Any]:
    """Simulate one bracket trade from shared paper fills.

    Entry: next bar open plus slippage. Stops and targets come from the plan.
    Same-bar rule: stop is checked before a target. Gap opens fill at the open.
    """
    if not plan.get("actionable"):
        return {"entered": False, "reason": plan.get("reason", "NOT_ACTIONABLE"), "fills": [], "exit_reason": None}
    if signal_index + 1 >= len(candles):
        return {"entered": False, "reason": "NO_NEXT_BAR", "fills": [], "exit_reason": None}
    assert account.preset is not None
    bps = D(str(account.preset.p("slippage_bps"))) if entry_bps is None else entry_bps
    entry_bar = candles[signal_index + 1]
    entry_price = slippage_price(entry_bar.open, bps, "BUY", account.tick)
    units = D(plan["sizing"]["units"])
    stop = D(plan["stop"]["stop"])
    t1 = D(plan["targets"]["target_1"])
    t2 = D(plan["targets"]["target_2"])
    r_unit = D(plan["stop"]["r_unit"])
    if units <= 0:
        return {"entered": False, "reason": "NO_UNITS", "fills": [], "exit_reason": None}
    # Entry can gap below the stop. If so the trade is not entered (stand-down rule).
    if entry_price <= stop:
        return {"entered": False, "reason": "ENTRY_BELOW_STOP", "fills": [], "exit_reason": None}
    initial_risk = units * (D(plan["entry"]) - stop)
    try:
        account.buy(
            instrument_id,
            units,
            entry_price,
            entry_bar.open_time.isoformat(),
            reason="MARKET",
            bar_time=entry_bar.open_time.isoformat(),
            stop=stop,
            target_1=t1,
            target_2=t2,
            initial_risk=initial_risk,
        )
    except PaperError as exc:
        return {"entered": False, "reason": exc.code, "fills": [], "exit_reason": None}

    fills: list[dict[str, Any]] = [account.fills[-1]]
    remaining = units
    t1_hit = False
    exit_reason = None
    exit_index: int | None = None
    end = min(len(candles), signal_index + 1 + horizon_bars)
    for i in range(signal_index + 2, end):
        bar = candles[i]
        ts = bar.open_time.isoformat()
        working_stop = stop
        if t1_hit:
            working_stop = max(stop, D(plan["entry"]))
        # Gap handling at the open.
        if bar.open <= working_stop:
            px = slippage_price(bar.open, bps, "SELL", account.tick)
            account.sell(instrument_id, remaining, px, ts, reason="GAP", bar_time=ts)
            fills.append(account.fills[-1])
            exit_reason = "STOP_HIT_GAP"
            exit_index = i
            remaining = ZERO
            break
        if bar.open >= t2:
            px = slippage_price(bar.open, bps, "SELL", account.tick)
            account.sell(instrument_id, remaining, px, ts, reason="GAP", bar_time=ts)
            fills.append(account.fills[-1])
            exit_reason = "T2_HIT_GAP"
            exit_index = i
            remaining = ZERO
            break
        # Same-bar rule: stop first.
        if bar.low <= working_stop:
            px = slippage_price(working_stop, bps, "SELL", account.tick)
            account.sell(instrument_id, remaining, px, ts, reason="STOP", bar_time=ts)
            fills.append(account.fills[-1])
            exit_reason = "T1_BREAKEVEN_STOP" if t1_hit else "STOP_HIT"
            exit_index = i
            remaining = ZERO
            break
        if bar.high >= t2:
            px = slippage_price(t2, bps, "SELL", account.tick)
            account.sell(instrument_id, remaining, px, ts, reason="TAKE_PROFIT", bar_time=ts)
            fills.append(account.fills[-1])
            exit_reason = "T2_HIT"
            exit_index = i
            remaining = ZERO
            break
        if not t1_hit and bar.high >= t1:
            t1_hit = True
            part, note = partial_qty(remaining, Decimal("0.5"), account.step, account.min_qty)
            if part > 0:
                px = slippage_price(t1, bps, "SELL", account.tick)
                account.sell(instrument_id, part, px, ts, reason="TAKE_PROFIT", bar_time=ts)
                fills.append(account.fills[-1])
                remaining -= part
                if note == "SELL_ALL_BELOW_MINIMUM" or remaining == 0:
                    exit_reason = "T1_HIT_ALL"
                    exit_index = i
                    remaining = ZERO
                    break
    if remaining > 0:
        if end - 1 > signal_index + 1:
            last = candles[end - 1]
            px = slippage_price(last.close, bps, "SELL", account.tick)
            account.sell(instrument_id, remaining, px, last.open_time.isoformat(), reason="EOD_MARK", bar_time=last.open_time.isoformat())
            fills.append(account.fills[-1])
            exit_reason = "HORIZON_END"
            exit_index = end - 1
        else:
            exit_reason = "OPEN_AT_DATA_END"
    return {
        "entered": True,
        "reason": None,
        "fills": fills,
        "exit_reason": exit_reason,
        "exit_index": exit_index,
        "initial_risk": str(round2(initial_risk)),
        "entry_price": str(entry_price),
        "units": str(units),
        "r_unit": str(r_unit),
        "t1_hit": t1_hit,
    }
