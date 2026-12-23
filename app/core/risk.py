"""Pure risk engine: stops, targets, R:R, sizing, costs, limits, drawdown, stress.

Version: risk-1.0.0

Binding rules:
- Sizing never reads probability or EV.
- Units always round down. Stops and targets round down to the tick.
- Money is exact Decimal; results are returned as strings for storage.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from .costs import CostPreset, cost_in_r, preset_for, round_trip_cost, trade_costs
from .money import D, ZERO, floor_to_step, floor_to_tick, round2

RISK_VERSION = "risk-1.0.0"
HUNDRED = Decimal("100")

ATR_MULT = {"IN_STOCK": Decimal("2.0"), "IN_INDEX": Decimal("2.0"), "CRYPTO": Decimal("2.5")}
DEFAULT_MAX_STOP_PCT = {"IN_STOCK": Decimal("8"), "IN_INDEX": Decimal("8"), "CRYPTO": Decimal("10")}
DEFAULT_SINGLE_CAP = {"IN_STOCK": Decimal("20"), "IN_INDEX": Decimal("20"), "CRYPTO": Decimal("10")}


@dataclass(frozen=True)
class PlanConfig:
    market: str = "IN_STOCK"
    currency: str = "INR"
    tick: Decimal = Decimal("0.05")
    step: Decimal = Decimal("1")
    min_qty: Decimal = Decimal("1")
    min_value: Decimal = Decimal("0")
    capital: Decimal = Decimal("100000")
    risk_pct: Decimal = Decimal("0.5")
    include_costs_in_budget: bool = False
    max_stop_pct: Decimal | None = None
    single_cap_pct: Decimal | None = None
    heat_cap_pct: Decimal = Decimal("6")
    sector_cap_pct: Decimal = Decimal("30")
    crypto_cap_pct: Decimal = Decimal("25")
    preset: CostPreset | None = None
    deployable_cash: Decimal | None = None
    current_open_risk: Decimal = ZERO
    sector_value: Decimal = ZERO
    crypto_value: Decimal = ZERO


def _sv(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _px(value: Decimal, tick: Decimal) -> str:
    """Price string rounded to the tick's decimal places (for example 485.00 for a 0.05 tick)."""
    return str(value.quantize(tick))


def _ratio(value: Decimal | float) -> str:
    """Stable ratio string with up to 4 decimals and at least one decimal place."""
    return str(Decimal(str(round(float(value), 4))))


def _to_dec(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else D(str(value))


# ---------------------------------------------------------------- stops


def select_stop(
    entry: Decimal,
    atr: Decimal,
    structure_stop: Decimal | None = None,
    market: str = "IN_STOCK",
    tick: Decimal = Decimal("0.05"),
    max_stop_pct: Decimal | None = None,
) -> dict[str, Any]:
    entry = _to_dec(entry)
    atr = _to_dec(atr)
    if entry <= 0:
        raise ValueError("entry must be positive")
    if atr < 0:
        raise ValueError("ATR must not be negative")
    cap_pct = _to_dec(max_stop_pct) if max_stop_pct is not None else DEFAULT_MAX_STOP_PCT.get(market, Decimal("8"))
    mult = ATR_MULT.get(market, Decimal("2.0"))
    cap_distance = entry * cap_pct / HUNDRED
    noise_floor = atr  # 1.0 x ATR

    candidates: dict[str, Any] = {"structure": None, "atr": None, "percent_cap": None}
    atr_stop_raw = entry - mult * atr
    atr_stop = floor_to_tick(atr_stop_raw, tick)
    candidates["atr"] = _px(atr_stop, tick)
    cap_stop = floor_to_tick(entry - cap_distance, tick)
    candidates["percent_cap"] = _px(cap_stop, tick)

    structure_valid = False
    structure_stop_r = None
    if structure_stop is not None:
        structure_stop = _to_dec(structure_stop)
        struct_dist = entry - structure_stop
        if struct_dist <= 0:
            structure_reason = "structure_not_below_entry"
        elif struct_dist < noise_floor:
            structure_stop_r = floor_to_tick(entry - noise_floor, tick)
            structure_valid = True
            structure_reason = "moved_to_noise_floor"
        else:
            structure_stop_r = floor_to_tick(structure_stop, tick)
            structure_valid = True
            structure_reason = "valid"
        if structure_valid:
            candidates["structure"] = _px(structure_stop_r, tick)
    else:
        structure_reason = "unavailable"

    # A stop at or below zero is not usable.
    if atr_stop <= 0:
        atr_stop = tick
        candidates["atr"] = _px(atr_stop, tick)

    if structure_valid and structure_stop_r is not None:
        if structure_stop_r <= atr_stop:
            wider, method = structure_stop_r, "STRUCTURE"
        else:
            wider, method = atr_stop, "ATR"
    else:
        wider, method = atr_stop, "ATR"

    if noise_floor > cap_distance:
        # Even the 1 ATR noise floor is wider than the cap: not actionable.
        return {
            "actionable": False,
            "reason": "STOP_TOO_WIDE_FOR_SAFE_SIZE",
            "method": "PERCENT_CAP",
            "stop": _px(cap_stop, tick),
            "r_unit": str(round2(entry - cap_stop)),
            "candidates": candidates,
            "structure_reason": structure_reason,
            "atr": str(atr),
            "noise_floor": str(round2(noise_floor)),
            "cap_distance": str(round2(cap_distance)),
            "stop_distance_pct": str(round2(cap_distance / entry * HUNDRED)),
        }

    if entry - wider > cap_distance:
        stop, method = cap_stop, "PERCENT_CAP"
    else:
        stop, method = wider, method

    if stop >= entry or stop <= 0:
        return {
            "actionable": False,
            "reason": "INVALID_STOP",
            "method": method,
            "stop": None,
            "r_unit": None,
            "candidates": candidates,
            "structure_reason": structure_reason,
            "atr": str(atr),
            "noise_floor": str(round2(noise_floor)),
            "cap_distance": str(round2(cap_distance)),
            "stop_distance_pct": None,
        }

    r_unit = round2(entry - stop)
    return {
        "actionable": True,
        "reason": None,
        "method": method,
        "stop": _px(stop, tick),
        "r_unit": str(r_unit),
        "candidates": candidates,
        "structure_reason": structure_reason,
        "atr": str(atr),
        "noise_floor": str(round2(noise_floor)),
        "cap_distance": str(round2(cap_distance)),
        "stop_distance_pct": str(round2((entry - stop) / entry * HUNDRED)),
        "atr_multiple": str(round2((entry - stop) / atr)) if atr > 0 else None,
    }


# ---------------------------------------------------------------- targets


def select_targets(
    entry: Decimal,
    stop: Decimal,
    resistances: list[Decimal] | list[float] | None = None,
    tick: Decimal = Decimal("0.05"),
) -> dict[str, Any]:
    entry = _to_dec(entry)
    stop = _to_dec(stop)
    r_unit = entry - stop
    if r_unit <= 0:
        raise ValueError("stop must be below entry")
    levels = sorted(Decimal(str(r)) for r in (resistances or []))

    t1_level = entry + Decimal("1.5") * r_unit
    t1_source = "R_MULTIPLE"
    max_t1_structure = entry + Decimal("3.0") * r_unit
    for level in levels:
        if level >= entry + Decimal("1.5") * r_unit and level <= max_t1_structure:
            candidate = floor_to_tick(level, tick)
            if candidate >= entry + Decimal("1.5") * r_unit:
                t1_level = candidate
                t1_source = "STRUCTURE"
                break
    t1 = floor_to_tick(t1_level, tick)
    if t1 <= entry:
        t1 = entry + tick

    t2_base = entry + Decimal("2.0") * r_unit
    t2_level = t2_base
    t2_source = "R_MULTIPLE"
    justification = None
    for level in levels:
        if level > t1 and level >= t2_base:
            candidate = floor_to_tick(level, tick)
            if candidate < t2_base:
                continue
            t2_level = candidate
            t2_source = "STRUCTURE"
            break
    t2 = floor_to_tick(t2_level, tick)
    max_4r = entry + Decimal("4.0") * r_unit
    max_3r = entry + Decimal("3.0") * r_unit
    if t2 > max_4r:
        t2 = floor_to_tick(max_4r, tick)
        justification = "CAPPED_AT_4R_MAXIMUM_RULE"
    elif t2 > max_3r:
        justification = "STRUCTURE_ABOVE_3R"
    if t2 <= t1:
        t2 = floor_to_tick(max(t2_base, t1 + tick), tick)
    return {
        "target_1": _px(t1, tick),
        "target_2": _px(t2, tick),
        "t1_source": t1_source,
        "t2_source": t2_source,
        "t2_justification": justification,
        "rr_t1": _ratio((t1 - entry) / r_unit),
        "rr_primary": _ratio((t2 - entry) / r_unit),
        "r_unit": str(round2(r_unit)),
    }


# ---------------------------------------------------------------- R:R


def rr_metrics(
    entry: Decimal,
    stop: Decimal,
    target_1: Decimal,
    target_2: Decimal,
    units: Decimal,
    market: str = "IN_STOCK",
    preset: CostPreset | None = None,
) -> dict[str, Any]:
    entry, stop = _to_dec(entry), _to_dec(stop)
    t1, t2, units = _to_dec(target_1), _to_dec(target_2), _to_dec(units)
    r_unit = entry - stop
    if r_unit <= 0:
        raise ValueError("stop must be below entry")
    p = preset or preset_for(market)
    gross_rr = (t2 - entry) / r_unit
    out: dict[str, Any] = {
        "r_unit": str(round2(r_unit)),
        "rr_t1": _ratio((t1 - entry) / r_unit),
        "rr_primary": _ratio(gross_rr),
        "net_rr_primary": None,
        "net_rr_t1": None,
        "c_r": None,
        "costs_at_stop": None,
        "costs_at_target": None,
    }
    if units <= 0:
        return out
    rt_stop = round_trip_cost(units, entry, stop, market, p)
    rt_t1 = round_trip_cost(units, entry, t1, market, p)
    rt_t2 = round_trip_cost(units, entry, t2, market, p)
    costs_stop = D(rt_stop["total_all_in"])
    costs_t2 = D(rt_t2["total_all_in"])
    costs_t1 = D(rt_t1["total_all_in"])
    net_reward = units * (t2 - entry) - costs_t2
    net_risk = units * r_unit + costs_stop
    net_rr = net_reward / net_risk if net_risk > 0 else None
    net_t1 = (units * (t1 - entry) - costs_t1) / net_risk if net_risk > 0 else None
    out.update(
        {
            "net_rr_primary": _ratio(net_rr) if net_rr is not None else None,
            "net_rr_t1": _ratio(net_t1) if net_t1 is not None else None,
            "c_r": _ratio(cost_in_r(costs_stop, units, r_unit)),
            "costs_at_stop": rt_stop["total_all_in"],
            "costs_at_target": rt_t2["total_all_in"],
        }
    )
    return out


# ---------------------------------------------------------------- sizing


def _max_units_by(units: Decimal, step: Decimal, predicate: Callable[[Decimal], bool]) -> Decimal:
    """Largest k*step <= units that satisfies a monotonic predicate. Returns floor_step(units, step) if none..."""
    max_k = int((units / step).to_integral_value(rounding="ROUND_FLOOR"))
    if max_k <= 0:
        return ZERO
    if predicate(units):
        return units
    lo, hi = 0, max_k
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if predicate(step * mid):
            lo = mid
        else:
            hi = mid - 1
    return step * lo


def position_size(
    capital: Decimal,
    risk_pct: Decimal,
    entry: Decimal,
    stop: Decimal,
    *,
    market: str = "IN_STOCK",
    step: Decimal = Decimal("1"),
    min_qty: Decimal = Decimal("1"),
    min_value: Decimal = Decimal("0"),
    preset: CostPreset | None = None,
    include_costs_in_budget: bool = False,
    single_cap_pct: Decimal | None = None,
    deployable_cash: Decimal | None = None,
    adv20_value: Decimal | None = None,
    current_open_risk: Decimal = ZERO,
    heat_cap_pct: Decimal = Decimal("6"),
    sector_value: Decimal = ZERO,
    sector_cap_pct: Decimal = Decimal("30"),
    crypto_value: Decimal = ZERO,
    crypto_cap_pct: Decimal = Decimal("25"),
) -> dict[str, Any]:
    capital, risk_pct = _to_dec(capital), _to_dec(risk_pct)
    entry, stop = _to_dec(entry), _to_dec(stop)
    step, min_qty, min_value = _to_dec(step), _to_dec(min_qty), _to_dec(min_value)
    p = preset or preset_for(market)
    if capital <= 0:
        return {
            "actionable": False,
            "reason": "CAPITAL_NOT_SET",
            "units": "0",
            "raw_units": "0",
            "adjustments": [],
            "risk_budget": "0.00",
        }
    if entry <= stop or stop <= 0:
        return {
            "actionable": False,
            "reason": "INVALID_STOP",
            "units": "0",
            "raw_units": "0",
            "adjustments": [],
            "risk_budget": str(round2(capital * risk_pct / HUNDRED)),
        }
    risk_budget = capital * risk_pct / HUNDRED
    r_unit = entry - stop

    def buy_cost(u: Decimal) -> Decimal:
        if u <= 0:
            return ZERO
        return D(trade_costs("BUY", u, entry, market, p)["total_costs"])

    raw_units = floor_to_step(risk_budget / r_unit, step)
    units = raw_units
    if include_costs_in_budget and units > 0:
        for _ in range(8):
            rt = round_trip_cost(units, entry, stop, market, p)
            per_unit = D(rt["total_statutory"]) / units
            new_units = floor_to_step(risk_budget / (r_unit + per_unit), step)
            if new_units == units:
                break
            units = new_units
            if units <= 0:
                break

    adjustments: list[dict[str, str]] = []

    def apply_cap(name: str, pred: Callable[[Decimal], bool], limit_value: str) -> None:
        nonlocal units
        before = units
        units = _max_units_by(units, step, pred)
        if units < before:
            adjustments.append({"limit": name, "before": str(before), "after": str(units), "limit_value": limit_value})

    cap_pct = _to_dec(single_cap_pct) if single_cap_pct is not None else DEFAULT_SINGLE_CAP.get(market, Decimal("20"))
    single_limit = capital * cap_pct / HUNDRED
    apply_cap("SINGLE_NAME_CAP", lambda u: u * entry + buy_cost(u) <= single_limit, str(round2(single_limit)))

    if adv20_value is not None and _to_dec(adv20_value) > 0:
        liq_limit = _to_dec(adv20_value) * Decimal("0.10")
        apply_cap("LIQUIDITY_CAP", lambda u: u * entry <= liq_limit, str(round2(liq_limit)))

    if deployable_cash is not None:
        cash = _to_dec(deployable_cash)
        apply_cap("AVAILABLE_CASH", lambda u: u * entry + buy_cost(u) <= cash, str(round2(cash)))

    heat_limit = capital * _to_dec(heat_cap_pct) / HUNDRED - _to_dec(current_open_risk)
    apply_cap("PORTFOLIO_HEAT", lambda u: u * r_unit <= max(heat_limit, ZERO), str(round2(max(heat_limit, ZERO))))

    if market != "CRYPTO":
        sector_limit = capital * _to_dec(sector_cap_pct) / HUNDRED - _to_dec(sector_value)
        apply_cap(
            "SECTOR_CAP",
            lambda u: u * entry <= max(sector_limit, ZERO),
            str(round2(max(sector_limit, ZERO))),
        )
    else:
        crypto_limit = capital * _to_dec(crypto_cap_pct) / HUNDRED - _to_dec(crypto_value)
        apply_cap(
            "CRYPTO_TOTAL_CAP",
            lambda u: u * entry <= max(crypto_limit, ZERO),
            str(round2(max(crypto_limit, ZERO))),
        )

    limit_blocked = units <= 0 and bool(adjustments)
    if units <= 0 or units < min_qty or units * entry < min_value:
        return {
            "actionable": False,
            "reason": "LIMIT_BLOCKED" if limit_blocked else "POSITION_TOO_SMALL",
            "units": "0",
            "raw_units": str(raw_units),
            "adjustments": adjustments,
            "risk_budget": str(round2(risk_budget)),
            "entry_value": str(round2(units * entry)),
        }

    value = units * entry
    buy = trade_costs("BUY", units, entry, market, p)
    rt_stop = round_trip_cost(units, entry, stop, market, p)
    planned_loss = units * r_unit
    max_loss_at_stop = planned_loss + D(rt_stop["total_all_in"])
    return {
        "actionable": True,
        "reason": None,
        "units": str(units),
        "raw_units": str(raw_units),
        "adjustments": adjustments,
        "risk_budget": str(round2(risk_budget)),
        "r_unit": str(round2(r_unit)),
        "entry_value": str(round2(value)),
        "buy_costs": buy["total_costs"],
        "planned_loss_at_stop": str(round2(planned_loss)),
        "costs_estimate": str(round2(D(rt_stop["total_all_in"]))),
        "costs_statutory": rt_stop["total_statutory"],
        "max_loss_at_stop": str(round2(max_loss_at_stop)),
        "max_loss_pct": str(round2(max_loss_at_stop / capital * HUNDRED)),
        "position_pct_of_capital": str(round2(value / capital * HUNDRED)),
        "open_risk_after": str(round2(_to_dec(current_open_risk) + planned_loss)),
        "include_costs_in_budget": include_costs_in_budget,
    }


# ---------------------------------------------------------------- break-even, EV, stress


def break_even_win_rate(rr_primary: Decimal, c_r: Decimal) -> Decimal:
    """p_be = (1 + c_R) / (1 + Rr). Always allowed (not a probability estimate)."""
    rr_primary, c_r = _to_dec(rr_primary), _to_dec(c_r)
    return (Decimal("1") + c_r) / (Decimal("1") + rr_primary)


def expected_value(p_win: Decimal | None, rr_primary: Decimal, c_r: Decimal) -> Decimal | None:
    """Two-outcome EV in R units. Returns None when no calibrated probability is available."""
    if p_win is None:
        return None
    p = _to_dec(p_win)
    if p < 0 or p > 1:
        raise ValueError("p_win must be between 0 and 1")
    rr_primary, c_r = _to_dec(rr_primary), _to_dec(c_r)
    return p * (rr_primary - c_r) - (Decimal("1") - p) * (Decimal("1") + c_r)


def gap_stress(
    units: Decimal,
    entry: Decimal,
    stop: Decimal,
    *,
    market: str = "IN_STOCK",
    preset: CostPreset | None = None,
    gap_pct: Decimal = Decimal("4"),
    slippage_mult: Decimal = Decimal("2"),
) -> dict[str, Any]:
    """5th-percentile gap: the market opens `gap_pct` below the stop and fills with 2x slippage."""
    units, entry, stop = _to_dec(units), _to_dec(entry), _to_dec(stop)
    gap_pct, slippage_mult = _to_dec(gap_pct), _to_dec(slippage_mult)
    p = preset or preset_for(market)
    r_unit = entry - stop
    open_price = stop * (Decimal("1") - gap_pct / HUNDRED)
    bps = p.p("slippage_bps") * slippage_mult
    fill = open_price * (Decimal("1") - bps / Decimal("10000"))
    loss_at_fill = units * (entry - fill)
    rt = round_trip_cost(units, entry, stop, market, p)
    # Slippage is already inside the gap fill price, so only statutory costs are added.
    total = loss_at_fill + D(rt["total_statutory"])
    r_total = units * r_unit
    return {
        "gap_pct": str(gap_pct),
        "assumed_open": str(round2(open_price)),
        "assumed_fill": str(round2(fill)),
        "loss_at_fill": str(round2(loss_at_fill)),
        "estimated_costs": str(round2(D(rt["total_statutory"]))),
        "total_loss": str(round2(total)),
        "r_multiple": str(round(total / r_total, 3)) if r_total > 0 else None,
        "slippage_bps_used": str(bps),
        "note": "Estimate only. Real gap fills can be worse.",
    }


# ---------------------------------------------------------------- portfolio limits


def check_limits(
    units: Decimal,
    entry: Decimal,
    capital: Decimal,
    *,
    market: str = "IN_STOCK",
    existing_value: Decimal = ZERO,
    sector_value: Decimal = ZERO,
    crypto_value: Decimal = ZERO,
    open_risk: Decimal = ZERO,
    position_count: int = 0,
    sector: str | None = None,
    planned_risk: Decimal | None = None,
    single_cap_pct: Decimal | None = None,
    sector_cap_pct: Decimal = Decimal("30"),
    crypto_cap_pct: Decimal = Decimal("25"),
    heat_cap_pct: Decimal = Decimal("6"),
    max_positions: int = 10,
) -> dict[str, Any]:
    units, entry, capital = _to_dec(units), _to_dec(entry), _to_dec(capital)
    value = units * entry
    cap_pct = _to_dec(single_cap_pct) if single_cap_pct is not None else DEFAULT_SINGLE_CAP.get(market, Decimal("20"))
    checks: list[dict[str, Any]] = []

    def add(name: str, current: Decimal, limit: Decimal, extra: dict[str, Any] | None = None) -> None:
        passed = current <= limit + Decimal("0.01")
        checks.append(
            {
                "limit": name,
                "pass": passed,
                "current": str(round2(current)),
                "limit_value": str(round2(limit)),
                "excess": "0.00" if passed else str(round2(current - limit)),
                **(extra or {}),
            }
        )

    add("SINGLE_NAME_CAP", existing_value + value, capital * cap_pct / HUNDRED)
    if market == "CRYPTO":
        add("CRYPTO_TOTAL_CAP", crypto_value + value, capital * _to_dec(crypto_cap_pct) / HUNDRED)
    else:
        add(
            "SECTOR_CAP",
            sector_value + value,
            capital * _to_dec(sector_cap_pct) / HUNDRED,
            {"sector": sector or "Other"},
        )
    heat_add = _to_dec(planned_risk) if planned_risk is not None else ZERO
    add("PORTFOLIO_HEAT", open_risk + heat_add, capital * _to_dec(heat_cap_pct) / HUNDRED)
    add("MAX_POSITIONS", Decimal(position_count + 1), Decimal(max_positions))

    blocked = [c for c in checks if not c["pass"]]
    return {"pass": not blocked, "checks": checks, "blocked_limits": [c["limit"] for c in blocked]}


def largest_valid_units(
    capital: Decimal,
    entry: Decimal,
    *,
    market: str = "IN_STOCK",
    step: Decimal = Decimal("1"),
    existing_value: Decimal = ZERO,
    sector_value: Decimal = ZERO,
    crypto_value: Decimal = ZERO,
    sector_cap_pct: Decimal = Decimal("30"),
    crypto_cap_pct: Decimal = Decimal("25"),
    single_cap_pct: Decimal | None = None,
    max_value: Decimal | None = None,
) -> Decimal:
    """Largest step-aligned units that pass the value limits (used for suggestions)."""
    entry = _to_dec(entry)
    cap_pct = _to_dec(single_cap_pct) if single_cap_pct is not None else DEFAULT_SINGLE_CAP.get(market, Decimal("20"))
    limits = [capital * cap_pct / HUNDRED - existing_value]
    if market == "CRYPTO":
        limits.append(capital * _to_dec(crypto_cap_pct) / HUNDRED - crypto_value)
    else:
        limits.append(capital * _to_dec(sector_cap_pct) / HUNDRED - sector_value)
    room = max(min(limits), ZERO)
    if max_value is not None:
        room = min(room, max_value - existing_value)
    return floor_to_step(room / entry, step) if entry > 0 else ZERO


# ---------------------------------------------------------------- drawdown controls


def drawdown_pct(peak: Decimal, equity: Decimal) -> Decimal:
    peak, equity = _to_dec(peak), _to_dec(equity)
    if peak <= 0:
        return ZERO
    if equity >= peak:
        return ZERO
    return (peak - equity) / peak * HUNDRED


def drawdown_level(
    peak: Decimal,
    equity: Decimal,
    limit_pct: Decimal = Decimal("10"),
    current_level: str = "NONE",
    hard_confirmed: bool = False,
) -> dict[str, Any]:
    """Risk-budget control state with hysteresis. Never triggers selling."""
    dd = drawdown_pct(peak, equity)
    limit_pct = _to_dec(limit_pct)
    soft = limit_pct * Decimal("0.5")
    derisk = min(Decimal("5"), limit_pct * Decimal("0.75"))
    pause = limit_pct
    hard = limit_pct * Decimal("1.5")

    if dd >= hard:
        level = "HARD_PAUSE"
    elif dd >= pause:
        level = "PAUSE"
    elif dd >= derisk:
        level = "DERISK"
    elif dd >= soft:
        level = "SOFT"
    else:
        level = "NONE"

    order = ["NONE", "SOFT", "DERISK", "PAUSE", "HARD_PAUSE"]
    hysteresis_note = None
    if current_level in order:
        cur = order.index(current_level)
        new = order.index(level)
        trigger_for_current = {"SOFT": soft, "DERISK": derisk, "PAUSE": pause, "HARD_PAUSE": hard}.get(current_level)
        if cur > 0 and trigger_for_current is not None and dd >= trigger_for_current / Decimal("2"):
            # Stay at the current control until drawdown recovers above half of the trigger.
            if new < cur:
                level = current_level
                hysteresis_note = "HELD_BY_HYSTERESIS"
    if current_level == "HARD_PAUSE" and not hard_confirmed and level == "HARD_PAUSE":
        pass
    risk_multiplier = {"NONE": "1", "SOFT": "1", "DERISK": "0.5", "PAUSE": "0", "HARD_PAUSE": "0"}[level]
    new_entries_blocked = level in ("PAUSE", "HARD_PAUSE")
    return {
        "drawdown_pct": str(round2(dd)),
        "level": level,
        "previous_level": current_level,
        "risk_multiplier": risk_multiplier,
        "risk_pct_effective": None,
        "new_entries_blocked": new_entries_blocked,
        "buy_more_blocked": level in ("DERISK", "PAUSE", "HARD_PAUSE"),
        "existing_positions_action": "NONE",
        "hysteresis": hysteresis_note,
        "thresholds": {
            "soft": str(round2(soft)),
            "derisk": str(round2(derisk)),
            "pause": str(round2(pause)),
            "hard_pause": str(round2(hard)),
        },
    }


# ---------------------------------------------------------------- full plan


def build_plan(
    entry: Decimal,
    atr: Decimal,
    config: PlanConfig,
    *,
    structure_stop: Decimal | None = None,
    resistances: list[Decimal] | None = None,
    adv20_value: Decimal | None = None,
    probability: Decimal | None = None,
    city: None = None,
) -> dict[str, Any]:
    """Build the complete risk plan for a long trade. Probability never affects sizing."""
    entry, atr = _to_dec(entry), _to_dec(atr)
    p = config.preset or preset_for(config.market)
    stop_info = select_stop(
        entry, atr, structure_stop, market=config.market, tick=config.tick, max_stop_pct=config.max_stop_pct
    )
    if not stop_info["actionable"]:
        return {
            "version": RISK_VERSION,
            "actionable": False,
            "reason": stop_info["reason"],
            "stop": stop_info,
            "targets": None,
            "sizing": None,
            "rr": None,
            "probability": None,
            "ev": None,
            "stress_ev": None,
            "break_even_pct": None,
            "gap_stress": None,
        }
    stop = D(stop_info["stop"])
    targets = select_targets(entry, stop, resistances, tick=config.tick)
    sizing = position_size(
        config.capital,
        config.risk_pct,
        entry,
        stop,
        market=config.market,
        step=config.step,
        min_qty=config.min_qty,
        min_value=config.min_value,
        preset=p,
        include_costs_in_budget=config.include_costs_in_budget,
        single_cap_pct=config.single_cap_pct,
        deployable_cash=config.deployable_cash,
        adv20_value=adv20_value,
        current_open_risk=config.current_open_risk,
        heat_cap_pct=config.heat_cap_pct,
        sector_value=config.sector_value,
        sector_cap_pct=config.sector_cap_pct,
        crypto_value=config.crypto_value,
        crypto_cap_pct=config.crypto_cap_pct,
    )
    if not sizing["actionable"]:
        return {
            "version": RISK_VERSION,
            "actionable": False,
            "reason": sizing["reason"],
            "stop": stop_info,
            "targets": targets,
            "sizing": sizing,
            "rr": None,
            "probability": None,
            "ev": None,
            "stress_ev": None,
            "break_even_pct": None,
            "gap_stress": None,
        }
    units = D(sizing["units"])
    t1, t2 = D(targets["target_1"]), D(targets["target_2"])
    rr = rr_metrics(entry, stop, t1, t2, units, market=config.market, preset=p)
    c_r = D(rr["c_r"])
    be = break_even_win_rate(D(rr["rr_primary"]), c_r)
    ev = expected_value(probability, D(rr["rr_primary"]), c_r)
    stress_ev = expected_value(probability, D(rr["rr_primary"]), c_r * Decimal("2")) if probability is not None else None
    gap = gap_stress(units, entry, stop, market=config.market, preset=p)
    return {
        "version": RISK_VERSION,
        "actionable": True,
        "reason": None,
        "currency": p.currency,
        "cost_preset": p.name,
        "cost_preset_version": p.version,
        "entry": str(entry),
        "stop": stop_info,
        "targets": targets,
        "sizing": sizing,
        "rr": rr,
        "probability": None if probability is None else str(probability),
        "ev": None if ev is None else str(round(ev, 4)),
        "ev_currency": None if ev is None else str(round2(ev * units * (entry - stop))),
        "stress_ev": None if stress_ev is None else str(round(stress_ev, 4)),
        "break_even_pct": str(round(be * HUNDRED, 2)),
        "gap_stress": gap,
        "note": "Estimates only. Simulated fills can be worse in real markets.",
    }


def risk_plan_from_settings(
    entry: Decimal,
    atr: Decimal,
    market: str = "IN_STOCK",
    *,
    structure_stop: Decimal | None = None,
    resistances: list[Decimal] | None = None,
    settings: dict[str, Any] | None = None,
    capital: Decimal | None = None,
    include_costs_in_budget: bool | None = None,
    tick: Decimal | None = None,
    step: Decimal | None = None,
) -> dict[str, Any]:
    """Convenience wrapper that maps settings JSON to PlanConfig."""
    s = settings or {}
    risk = s.get("risk", {})
    is_crypto = market == "CRYPTO"
    if capital is None:
        capital = D(risk.get("capital_usdt", "1000")) if is_crypto else D(risk.get("capital_inr", "100000"))
    cfg = PlanConfig(
        market=market,
        currency="USDT" if is_crypto else "INR",
        tick=tick or (D("0.0001") if is_crypto else D("0.05")),
        step=step or (D("0.0001") if is_crypto else D("1")),
        min_qty=step or (D("0.0001") if is_crypto else D("1")),
        capital=capital,
        risk_pct=D(risk.get("risk_per_trade_pct", "0.5")),
        include_costs_in_budget=(
            bool(risk.get("include_costs_in_budget", False)) if include_costs_in_budget is None else include_costs_in_budget
        ),
        max_stop_pct=D(risk.get("crypto_max_stop_pct" if is_crypto else "stock_max_stop_pct", "10" if is_crypto else "8")),
        single_cap_pct=D(risk.get("single_crypto_cap_pct" if is_crypto else "single_stock_cap_pct", "10" if is_crypto else "20")),
        heat_cap_pct=D(risk.get("heat_cap_pct", "6")),
        sector_cap_pct=D(risk.get("sector_cap_pct", "30")),
        crypto_cap_pct=D(risk.get("crypto_total_cap_pct", "25")),
    )
    return build_plan(entry, atr, cfg, structure_stop=structure_stop, resistances=resistances)
