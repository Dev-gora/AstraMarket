"""Fundamentals core (pure): derive valuation, profitability and growth from reported statements.

No database or network here. Missing inputs give None, never a guessed value.
"""

from __future__ import annotations

from typing import Any

METHOD_NOTE = (
    "Ratios use the latest stored close and reported annual statement items from Yahoo Finance. "
    "Values are computed here (not vendor ratios). Missing items stay empty."
)


def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _r(value: float | None, digits: int = 2) -> float | None:
    if value is None:
        return None
    return round(value, digits)


def _safe_div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _growth(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / abs(prev) * 100.0


def derive(data: dict[str, Any] | None, *, price: float | None, dividends_ttm: float | None = None) -> dict[str, Any]:
    """Return ratios and flags from parsed fundamentals plus the latest price.

    data: {annual: [...], quarterly: [...], trailing: {...}, coverage: {...}}
    """
    out: dict[str, Any] = {
        "available": False,
        "ratios": {},
        "flags": {"value": False, "high_growth": False, "dividend": False, "quality_issue": None},
        "missing": [],
        "note": METHOD_NOTE,
    }
    if not data:
        out["missing"] = ["Financial statements are not loaded for this stock."]
        return out
    annual = sorted([r for r in (data.get("annual") or []) if isinstance(r, dict) and r.get("date")], key=lambda r: r["date"])
    if not annual:
        out["missing"] = ["No annual statement items were stored for this stock."]
        return out
    latest = annual[-1]
    prev = annual[-2] if len(annual) >= 2 else {}
    oldest = annual[0] if len(annual) >= 4 else None
    out["available"] = True
    out["latest_period"] = latest.get("date")
    out["periods"] = [r.get("date") for r in annual]

    net_income = _f(latest.get("net_income"))
    if net_income is None:
        net_income = _f((data.get("trailing") or {}).get("net_income"))
    equity = _f(latest.get("equity"))
    if equity is None:
        equity = _f((data.get("trailing") or {}).get("equity"))
    shares = _f(latest.get("shares"))
    debt = _f(latest.get("total_debt"))
    op_income = _f(latest.get("operating_income"))
    ebitda = _f(latest.get("ebitda"))
    div_paid = _f(latest.get("dividends_paid"))
    cur_assets = _f(latest.get("current_assets"))
    cur_liab = _f(latest.get("current_liabilities"))

    eps = _safe_div(net_income, shares) if (shares and shares > 0) else None
    book_value = _safe_div(equity, shares) if (shares and shares > 0 and equity is not None and equity > 0) else None
    market_cap = price * shares if (price and shares and shares > 0) else None
    pe = _safe_div(price, eps) if (price and eps and eps > 0) else None
    pb = _safe_div(price, book_value) if (price and book_value and book_value > 0) else None
    roe = _safe_div(net_income, equity) * 100.0 if (net_income is not None and equity and equity > 0) else None
    de = _safe_div(debt, equity) if (debt is not None and equity and equity > 0) else None
    payout = _safe_div(abs(div_paid) * 100.0, net_income) if (div_paid is not None and net_income and net_income > 0) else None
    div_yield = (dividends_ttm / price * 100.0) if (dividends_ttm and price) else None
    current_ratio = _safe_div(cur_assets, cur_liab) if (cur_assets is not None and cur_liab) else None
    ni_growth = _growth(net_income, _f(prev.get("net_income")))
    op_growth = _growth(op_income, _f(prev.get("operating_income")))
    equity_growth = _growth(equity, _f(prev.get("equity")))
    ni_cagr = None
    if len(annual) >= 4 and oldest is not None:
        a0 = _f(oldest.get("net_income"))
        if a0 and a0 > 0 and net_income and net_income > 0:
            ni_cagr = ((net_income / a0) ** (1.0 / 3.0) - 1.0) * 100.0
    ev = None
    if market_cap is not None and debt is not None:
        ev = market_cap + debt - (_f(latest.get("cash")) or 0.0)
    ev_ebitda = _safe_div(ev, ebitda) if (ev is not None and ebitda and ebitda > 0) else None

    ratios = {
        "market_cap": _r(market_cap, 0),
        "eps": _r(eps, 2),
        "pe": _r(pe, 2),
        "book_value": _r(book_value, 2),
        "pb": _r(pb, 2),
        "roe_pct": _r(roe, 2),
        "debt_to_equity": _r(de, 2),
        "dividend_yield_pct": _r(div_yield, 2),
        "dividend_payout_pct": _r(payout, 2),
        "net_income_growth_yoy_pct": _r(ni_growth, 2),
        "operating_income_growth_yoy_pct": _r(op_growth, 2),
        "equity_growth_yoy_pct": _r(equity_growth, 2),
        "net_income_cagr_3y_pct": _r(ni_cagr, 2),
        "current_ratio": _r(current_ratio, 2),
        "ev_ebitda": _r(ev_ebitda, 2),
        "shares_outstanding": _r(shares, 0),
        "net_income": _r(net_income, 0),
        "operating_income": _r(op_income, 0),
        "ebitda": _r(ebitda, 0),
        "equity": _r(equity, 0),
        "total_debt": _r(debt, 0),
        "price": _r(price, 2),
    }
    out["ratios"] = ratios

    missing: list[str] = []
    if pe is None:
        missing.append("P/E (EPS is not positive or shares are unavailable)")
    if pb is None:
        missing.append("P/B (book value is not positive or shares are unavailable)")
    if div_yield is None and not dividends_ttm:
        missing.append("Dividend yield (no dividend in the last 12 months)")
    missing.append("Revenue, quarterly EPS and EBITDA margin (Yahoo timeseries returned no revenue for tested symbols)")
    missing.append("Shareholding pattern (not available from the connected free sources)")
    out["missing"] = missing

    # Transparent screen flags. They use only the ratios above.
    value = bool(pe is not None and 0 < pe <= 25 and (pb is not None and 0 < pb <= 4.0) and (roe is None or roe >= 8))
    growth = bool(((ni_growth is not None and ni_growth >= 15) or (ni_cagr is not None and ni_cagr >= 12)) and (net_income is not None and net_income > 0))
    dividend = bool(div_yield is not None and div_yield >= 2.0 and (payout is None or payout <= 90))
    out["flags"] = {
        "value": value,
        "high_growth": growth,
        "dividend": dividend,
        "quality_issue": "Negative or zero profit" if (net_income is not None and net_income <= 0) else None,
    }
    return out


def format_inr(value: Any, digits: int = 0) -> str:
    """Format a number in Indian digit grouping (lakh/crore style separators are left to the UI)."""
    if value is None:
        return "-"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "-"
    return f"{v:,.{digits}f}"
