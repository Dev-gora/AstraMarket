"""Risk calculator service entry point. Pure calculation; nothing is saved."""

from __future__ import annotations

from typing import Any

from ..core.costs import preset_for
from ..core.money import D
from ..core.risk import PlanConfig, build_plan


class RiskInputError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def calculate_risk(payload: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    try:
        entry = D(str(payload["entry"]))
        atr = D(str(payload["atr"]))
        market = str(payload.get("market", "IN_STOCK"))
        if market not in ("IN_STOCK", "IN_INDEX", "CRYPTO"):
            raise RiskInputError("BAD_MARKET", "Market must be IN_STOCK, IN_INDEX, or CRYPTO")
        risk_settings = settings.get("risk", {})
        is_crypto = market == "CRYPTO"
        capital = D(str(payload.get("capital", risk_settings.get("capital_usdt" if is_crypto else "capital_inr", "1000" if is_crypto else "100000"))))
        risk_pct = D(str(payload.get("risk_pct", risk_settings.get("risk_per_trade_pct", "0.5"))))
        if risk_pct <= 0 or risk_pct > 2:
            raise RiskInputError("RISK_PCT_RANGE", "Risk per trade must be above 0 and at most 2 percent")
        tick = D(str(payload.get("tick", "0.0001" if is_crypto else "0.05")))
        step = D(str(payload.get("step", "0.0001" if is_crypto else "1")))
        structure = D(str(payload["structure_stop"])) if payload.get("structure_stop") not in (None, "") else None
        resistances = [D(str(x)) for x in (payload.get("resistances") or [])]
        include_costs = payload.get("include_costs_in_budget")
        if include_costs is None:
            include_costs = bool(risk_settings.get("include_costs_in_budget", False))
        cfg = PlanConfig(
            market=market,
            currency="USDT" if is_crypto else "INR",
            tick=tick,
            step=step,
            min_qty=step,
            min_value=D(str(payload.get("min_value", "0"))),
            capital=capital,
            risk_pct=risk_pct,
            include_costs_in_budget=bool(include_costs),
            max_stop_pct=D(str(payload.get("max_stop_pct", risk_settings.get("crypto_max_stop_pct" if is_crypto else "stock_max_stop_pct", "10" if is_crypto else "8")))),
            single_cap_pct=D(str(payload.get("single_cap_pct", risk_settings.get("single_crypto_cap_pct" if is_crypto else "single_stock_cap_pct", "10" if is_crypto else "20")))),
            heat_cap_pct=D(str(risk_settings.get("heat_cap_pct", "6"))),
            sector_cap_pct=D(str(risk_settings.get("sector_cap_pct", "30"))),
            crypto_cap_pct=D(str(risk_settings.get("crypto_total_cap_pct", "25"))),
            preset=preset_for(market),
        )
        plan = build_plan(entry, atr, cfg, structure_stop=structure, resistances=resistances or None, probability=None)
        plan["paper_only"] = True
        plan["saved"] = False
        plan["note"] = "Calculator result only. Nothing was saved. Probability is not used and not shown."
        return plan
    except RiskInputError:
        raise
    except (KeyError, ValueError, ArithmeticError) as exc:
        raise RiskInputError("BAD_INPUT", f"Risk input is not valid: {exc}") from exc
