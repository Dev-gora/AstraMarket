"""Shared transaction-cost model (RISK spec section 13, PAPER spec section 8).

All amounts are exact decimals. Each component is rounded to the nearest paisa
(half up) per fill, and totals are the sum of rounded components.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .money import D, round2

HUNDRED = Decimal("100")
BASIS_POINTS = Decimal("10000")


@dataclass(frozen=True)
class CostPreset:
    name: str
    version: str
    market: str
    currency: str
    params: dict[str, str] = field(default_factory=dict)
    note: str = "Verify current rates."

    def p(self, key: str, default: str = "0") -> Decimal:
        return D(self.params.get(key, default))

    def flag(self, key: str, default: bool = False) -> bool:
        v = self.params.get(key)
        if v is None:
            return default
        if isinstance(v, bool):
            return v
        return str(v).lower() in ("1", "true", "yes", "on")


STOCK_INR = CostPreset(
    name="india_equity_delivery_v1",
    version="v1",
    market="IN_STOCK",
    currency="INR",
    note="Default discount-broker delivery preset. Verify current rates before relying on it.",
    params={
        "brokerage_pct": "0",
        "brokerage_cap": "20",
        "stt_pct": "0.1",
        "exchange_pct": "0.00297",
        "sebi_pct": "0.0001",
        "stamp_buy_pct": "0.015",
        "gst_pct": "18",
        "dp_charge": "13.50",
        "dp_gst_pct": "18",
        "include_dp": "true",
        "slippage_bps": "5",
    },
)

CRYPTO_USDT = CostPreset(
    name="coindcx_spot_v1",
    version="v1",
    market="CRYPTO",
    currency="USDT",
    note="Default CoinDCX spot preset. Fee tiers vary. Verify current rates.",
    params={
        "fee_pct": "0.1",
        "tds_sell_pct": "1",
        "slippage_bps": "10",
    },
)

PRESETS = {p.name: p for p in (STOCK_INR, CRYPTO_USDT)}


def preset_from_dict(data: dict[str, Any]) -> CostPreset:
    return CostPreset(
        name=str(data["name"]),
        version=str(data.get("version", "v1")),
        market=str(data["market"]),
        currency=str(data["currency"]),
        params={k: str(v) for k, v in data.items() if k not in ("name", "version", "market", "currency", "note")},
        note=str(data.get("note", "Verify current rates.")),
    )


def preset_for(market: str) -> CostPreset:
    return CRYPTO_USDT if market == "CRYPTO" else STOCK_INR


def _pct(value: Decimal, pct: Decimal) -> Decimal:
    return round2(value * pct / HUNDRED)


def stock_trade_costs(
    side: str,
    qty: Decimal,
    price: Decimal,
    preset: CostPreset = STOCK_INR,
    include_dp: bool = True,
    slippage_bps: Decimal | None = None,
    half_costs: bool = False,
) -> dict[str, Any]:
    """Costs for one stock fill. `half_costs=True` is used for the sell leg at the stop estimate."""
    if side not in ("BUY", "SELL"):
        raise ValueError("side must be BUY or SELL")
    if qty <= 0 or price <= 0:
        raise ValueError("qty and price must be positive")
    value = qty * price

    brokerage = _pct(value, preset.p("brokerage_pct"))
    cap = preset.p("brokerage_cap", "0")
    if cap > 0 and brokerage > cap:
        brokerage = round2(cap)
    stt = _pct(value, preset.p("stt_pct"))
    exchange = _pct(value, preset.p("exchange_pct"))
    sebi = _pct(value, preset.p("sebi_pct"))
    stamp = _pct(value, preset.p("stamp_buy_pct")) if side == "BUY" else Decimal("0.00")
    gst = round2((brokerage + exchange + sebi) * preset.p("gst_pct") / HUNDRED)
    dp = Decimal("0.00")
    dp_gst = Decimal("0.00")
    if side == "SELL" and include_dp and preset.flag("include_dp", True):
        dp = round2(preset.p("dp_charge"))
        dp_gst = round2(dp * preset.p("dp_gst_pct") / HUNDRED)

    total = brokerage + stt + exchange + sebi + stamp + gst + dp + dp_gst
    bps = preset.p("slippage_bps") if slippage_bps is None else slippage_bps
    slippage = round2(value * bps / BASIS_POINTS)
    return {
        "preset": preset.name,
        "preset_version": preset.version,
        "currency": preset.currency,
        "side": side,
        "value": str(round2(value)),
        "brokerage": str(brokerage),
        "stt": str(stt),
        "exchange": str(exchange),
        "sebi": str(sebi),
        "stamp": str(stamp),
        "gst": str(gst),
        "dp": str(dp),
        "dp_gst": str(dp_gst),
        "exchange_fee": "0.00",
        "tds": "0.00",
        "other": "0.00",
        "total_costs": str(total),
        "slippage": str(slippage),
        "all_in_cost": str(total + slippage),
        "cost_pct_of_value": str(round2(total / value * HUNDRED)) if value > 0 else "0.00",
    }


def crypto_trade_costs(
    side: str,
    qty: Decimal,
    price: Decimal,
    preset: CostPreset = CRYPTO_USDT,
    slippage_bps: Decimal | None = None,
) -> dict[str, Any]:
    """Costs for one crypto fill. TDS is a tax entry, not a trading cost."""
    if side not in ("BUY", "SELL"):
        raise ValueError("side must be BUY or SELL")
    if qty <= 0 or price <= 0:
        raise ValueError("qty and price must be positive")
    value = qty * price
    fee = _pct(value, preset.p("fee_pct"))
    tds = _pct(value, preset.p("tds_sell_pct")) if side == "SELL" else Decimal("0.00")
    total = fee
    bps = preset.p("slippage_bps") if slippage_bps is None else slippage_bps
    slippage = round2(value * bps / BASIS_POINTS)
    return {
        "preset": preset.name,
        "preset_version": preset.version,
        "currency": preset.currency,
        "side": side,
        "value": str(round2(value)),
        "brokerage": "0.00",
        "stt": "0.00",
        "exchange": "0.00",
        "sebi": "0.00",
        "stamp": "0.00",
        "gst": "0.00",
        "dp": "0.00",
        "dp_gst": "0.00",
        "exchange_fee": str(fee),
        "tds": str(tds),
        "other": "0.00",
        "total_costs": str(total),
        "slippage": str(slippage),
        "all_in_cost": str(total + slippage),
        "cost_pct_of_value": str(round2(total / value * HUNDRED)) if value > 0 else "0.00",
    }


def trade_costs(
    side: str,
    qty: Decimal,
    price: Decimal,
    market: str,
    preset: CostPreset | None = None,
    include_dp: bool = True,
    slippage_bps: Decimal | None = None,
) -> dict[str, Any]:
    p = preset or preset_for(market)
    if market == "CRYPTO" or p.market == "CRYPTO":
        return crypto_trade_costs(side, qty, price, p, slippage_bps=slippage_bps)
    return stock_trade_costs(side, qty, price, p, include_dp=include_dp, slippage_bps=slippage_bps)


def round_trip_cost(
    units: Decimal,
    entry: Decimal,
    exit_price: Decimal,
    market: str,
    preset: CostPreset | None = None,
    include_dp: bool = True,
) -> dict[str, Any]:
    """Exact statutory round-trip cost at the given prices (slippage tracked separately)."""
    p = preset or preset_for(market)
    buy = trade_costs("BUY", units, entry, market, p, include_dp=include_dp)
    sell = trade_costs("SELL", units, exit_price, market, p, include_dp=include_dp)
    total = D(buy["total_costs"]) + D(sell["total_costs"])
    slip = D(buy["slippage"]) + D(sell["slippage"])
    value = units * entry
    return {
        "buy": buy,
        "sell": sell,
        "total_statutory": str(total),
        "total_slippage": str(slip),
        "total_all_in": str(total + slip),
        "cost_pct_of_entry_value": str(round2(total / value * HUNDRED)) if value > 0 else "0.00",
        "currency": p.currency,
        "preset": p.name,
        "preset_version": p.version,
    }


def cost_in_r(costs: Decimal, units: Decimal, r_unit: Decimal) -> Decimal:
    """c_R = round_trip_cost_estimate / (units x R_unit)."""
    denom = units * r_unit
    if denom <= 0:
        raise ValueError("units and R must be positive")
    return costs / denom
