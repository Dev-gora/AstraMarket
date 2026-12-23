"""Portfolio analytics (pure): allocation, concentration, diversification, health.

Version: portfolio-1.0.0
"""

from __future__ import annotations

from typing import Any

PORTFOLIO_VERSION = "portfolio-1.0.0"


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def concentration_hhi(weights: list[float]) -> float:
    """Herfindahl index on 0..1 weights. 1 means one asset holds everything."""
    return round(sum(w * w for w in weights), 4)


def analyse_portfolio(
    holdings: list[dict[str, Any]],
    *,
    available_cash: float,
    protected_savings: float,
    risk_tolerance: str = "MEDIUM",
) -> dict[str, Any]:
    """Build allocation, concentration, diversification and a plain health view.

    Each holding must include: symbol, market, sector, quantity, avg_cost, price, value.
    Missing price falls back to avg_cost and is flagged.
    """
    total_holdings = sum(h["value"] for h in holdings)
    cash = max(0.0, available_cash)
    invested_plus_cash = total_holdings + cash
    weights = [h["value"] / total_holdings for h in holdings] if total_holdings > 0 else []
    hhi = concentration_hhi(weights)
    sector_values: dict[str, float] = {}
    market_values: dict[str, float] = {}
    for h in holdings:
        sector = h.get("sector") or "Other"
        sector_values[sector] = sector_values.get(sector, 0.0) + h["value"]
        market = "Crypto" if h.get("market") == "CRYPTO" else ("Index / ETF" if h.get("asset_class") in ("INDEX", "ETF") else "Indian stocks")
        market_values[market] = market_values.get(market, 0.0) + h["value"]
    top_weight = max(weights) if weights else 0.0
    sectors = [
        {"sector": k, "value": round(v, 2), "pct": round(v / total_holdings * 100.0, 2) if total_holdings else 0.0}
        for k, v in sorted(sector_values.items(), key=lambda kv: -kv[1])
    ]
    markets = [
        {"market": k, "value": round(v, 2), "pct": round(v / total_holdings * 100.0, 2) if total_holdings else 0.0}
        for k, v in sorted(market_values.items(), key=lambda kv: -kv[1])
    ]
    # Diversification score 0..100 from concentration and number of names.
    n_names = len([h for h in holdings if h["value"] > 0])
    if total_holdings <= 0:
        diversification = 0
    else:
        name_score = min(1.0, n_names / 10.0) * 50.0
        spread_score = (1.0 - hhi) * 50.0
        diversification = round(name_score + spread_score, 1)
    cash_pct = round(cash / invested_plus_cash * 100.0, 2) if invested_plus_cash > 0 else 0.0
    crypto_pct = round(market_values.get("Crypto", 0.0) / total_holdings * 100.0, 2) if total_holdings else 0.0
    top_sector = sectors[0] if sectors else None

    flags: list[dict[str, str]] = []
    if top_weight > 0.4:
        flags.append({"level": "WARN", "text": f"One holding is {top_weight * 100:.0f}% of your portfolio. A single fall would hurt a lot."})
    if top_sector and top_sector["pct"] > 50:
        flags.append({"level": "WARN", "text": f"{top_sector['sector']} is {top_sector['pct']:.0f}% of your portfolio. Sector concentration is high."})
    if crypto_pct > 25:
        flags.append({"level": "WARN", "text": f"Crypto is {crypto_pct:.0f}% of your portfolio. Crypto prices can move sharply."})
    if n_names > 0 and n_names < 5:
        flags.append({"level": "INFO", "text": f"You hold {n_names} assets. More names can spread risk, if each one is understood."})
    if cash_pct < 2 and total_holdings > 0:
        flags.append({"level": "INFO", "text": "You hold almost no cash. Some cash lets you act on new ideas without selling."})
    if protected_savings > 0 and cash > protected_savings * 0.5:
        flags.append({"level": "INFO", "text": "You have a large amount of investable cash compared with protected savings."})
    if risk_tolerance == "LOW" and crypto_pct > 10:
        flags.append({"level": "WARN", "text": "Your profile says low risk tolerance, but crypto is above 10% of holdings."})

    if not holdings:
        health = {"score": None, "grade": "NO_HOLDINGS", "summary": "You have no holdings yet. Add your real holdings to get portfolio insights."}
    else:
        penalty = 0.0
        if top_weight > 0.4:
            penalty += 20
        if top_sector and top_sector["pct"] > 50:
            penalty += 15
        if crypto_pct > 25:
            penalty += 15
        if n_names < 5:
            penalty += 10
        if cash_pct < 2:
            penalty += 5
        score = round(max(0.0, min(100.0, 50.0 + diversification * 0.5 - penalty)), 1)
        grade = "GOOD" if score >= 70 else ("FAIR" if score >= 45 else "NEEDS_ATTENTION")
        health = {
            "score": score,
            "grade": grade,
            "summary": "Health looks at spread of holdings, sector mix, crypto share, cash and the number of names. It does not judge whether each asset is good.",
        }

    return {
        "version": PORTFOLIO_VERSION,
        "total_holdings_value": round(total_holdings, 2),
        "available_cash": round(cash, 2),
        "protected_savings": round(protected_savings, 2),
        "invested_plus_cash": round(invested_plus_cash, 2),
        "cash_pct": cash_pct,
        "holdings_count": n_names,
        "top_holding_pct": round(top_weight * 100.0, 2),
        "concentration_hhi": hhi,
        "diversification_score": diversification,
        "sector_allocation": sectors,
        "market_allocation": markets,
        "health": health,
        "flags": flags,
    }


def cash_suggestion(
    *,
    available_cash: float,
    total_holdings: float,
    risk_tolerance: str,
    num_ideas: int,
) -> dict[str, Any]:
    """Plain cash allocation guidance from the profile. No personalised advice claim."""
    investable = available_cash
    if investable <= 0:
        return {"available_cash": 0.0, "suggested_per_idea": 0.0, "suggested_hold_cash": 0.0, "note": "No available cash is recorded in your profile."}
    max_per_idea_pct = {"LOW": 0.15, "MEDIUM": 0.20, "HIGH": 0.25}.get(risk_tolerance, 0.20)
    reserve_pct = 0.25 if total_holdings > 0 else 0.15
    hold = round(investable * reserve_pct, 2)
    deployable = investable - hold
    ideas = max(1, num_ideas)
    per_idea = min(deployable / ideas, investable * max_per_idea_pct)
    return {
        "available_cash": round(investable, 2),
        "suggested_hold_cash": hold,
        "suggested_per_idea": round(per_idea, 2),
        "note": "A simple split: keep some cash aside, and put a capped amount on each idea. Position size from the risk plan is still the limit.",
    }
