"""Yahoo Finance fundamentals-timeseries parser (unofficial, free public endpoint).

Fetches reported annual and quarterly statement items. No estimates are invented.
Some Yahoo items are often empty (for example total revenue); they are reported as
missing instead of being guessed.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

SOURCE_YAHOO_FUNDAMENTALS = "YAHOO_FUNDAMENTALS"
BASE_URL = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries"

# (yahoo type, our field name, statement group)
ANNUAL_ITEMS = [
    ("annualNetIncome", "net_income", "income"),
    ("annualNetIncomeCommonStockholders", "net_income_common", "income"),
    ("annualOperatingIncome", "operating_income", "income"),
    ("annualEBIT", "ebit", "income"),
    ("annualNormalizedEBITDA", "ebitda", "income"),
    ("annualPretaxIncome", "pretax_income", "income"),
    ("annualTaxProvision", "tax_provision", "income"),
    ("annualGrossProfit", "gross_profit", "income"),
    ("annualStockholdersEquity", "equity", "balance"),
    ("annualTotalAssets", "total_assets", "balance"),
    ("annualCurrentAssets", "current_assets", "balance"),
    ("annualCurrentLiabilities", "current_liabilities", "balance"),
    ("annualTotalDebt", "total_debt", "balance"),
    ("annualCashAndCashEquivalents", "cash", "balance"),
    ("annualOperatingCashFlow", "operating_cash_flow", "cashflow"),
    ("annualFreeCashFlow", "free_cash_flow", "cashflow"),
    ("annualCashDividendsPaid", "dividends_paid", "cashflow"),
    ("annualOrdinarySharesNumber", "shares", "shares"),
]
QUARTERLY_ITEMS = [
    ("quarterlyNetIncome", "net_income", "income"),
    ("quarterlyStockholdersEquity", "equity", "balance"),
    ("quarterlyTotalDebt", "total_debt", "balance"),
    ("quarterlyOrdinarySharesNumber", "shares", "shares"),
]
TRAILING_ITEMS = [
    ("trailingNetIncome", "net_income", "income"),
    ("trailingStockholdersEquity", "equity", "balance"),
]

# Reported items that this connector does not get from Yahoo. Listed so the UI is honest.
KNOWN_UNAVAILABLE = [
    "Total revenue and quarterly revenue (Yahoo returned no values for this item on the tested symbols)",
    "Quarterly EPS and quarterly EBITDA",
    "Shareholding pattern (promoter, FII, DII, public holding)",
    "Order book, management guidance and segment results",
]


def timeseries_url(symbol: str, period1: int, period2: int) -> str:
    types = [t for t, _, _ in ANNUAL_ITEMS + QUARTERLY_ITEMS + TRAILING_ITEMS]
    return f"{BASE_URL}/{quote(symbol, safe='')}?symbol={quote(symbol, safe='')}&type={','.join(types)}&period1={int(period1)}&period2={int(period2)}"


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_timeseries(payload: Any) -> dict[str, Any]:
    """Parse a Yahoo fundamentals-timeseries response into aligned annual/quarterly records."""
    if not isinstance(payload, dict):
        raise ValueError("Not a Yahoo fundamentals response")
    ts = payload.get("timeseries")
    if not isinstance(ts, dict):
        raise ValueError("Yahoo fundamentals response has no timeseries block")
    if ts.get("error"):
        err = ts["error"]
        raise ValueError(f"Yahoo fundamentals error: {err.get('description') or err.get('code')}")
    results = ts.get("result") or []
    by_type: dict[str, dict[str, tuple[float | None, str | None]]] = {}
    for block in results:
        if not isinstance(block, dict):
            continue
        meta = block.get("meta") or {}
        types = meta.get("type") or []
        if not types:
            continue
        ytype = types[0]
        rows = block.get(ytype)
        if not isinstance(rows, list):
            by_type[ytype] = {}
            continue
        out: dict[str, tuple[float | None, str | None]] = {}
        for item in rows:
            if not isinstance(item, dict):
                continue
            day = item.get("asOfDate")
            if not day:
                continue
            val = _num((item.get("reportedValue") or {}).get("raw"))
            if val is None:
                val = _num(item.get("reportedValue"))
            if val is None:
                continue
            out[str(day)] = (val, item.get("currencyCode"))
        by_type[ytype] = out

    def build(items: list[tuple[str, str, str]]) -> tuple[list[dict[str, Any]], str | None]:
        dates: set[str] = set()
        currency: str | None = None
        for ytype, _, _ in items:
            for day, (_, cur) in (by_type.get(ytype) or {}).items():
                dates.add(day)
                currency = currency or cur
        records: list[dict[str, Any]] = []
        for day in sorted(dates):
            rec: dict[str, Any] = {"date": day}
            found = False
            for ytype, field, _ in items:
                pair = (by_type.get(ytype) or {}).get(day)
                if pair is not None:
                    rec[field] = pair[0]
                    found = True
            if found:
                records.append(rec)
        return records, currency

    annual, cur_a = build(ANNUAL_ITEMS)
    quarterly, cur_q = build(QUARTERLY_ITEMS)
    trailing_records, cur_t = build(TRAILING_ITEMS)
    trailing = trailing_records[-1] if trailing_records else {}
    available = sorted({ytype for ytype, _ in {(t, f) for t, f, _ in ANNUAL_ITEMS + QUARTERLY_ITEMS + TRAILING_ITEMS} if by_type.get(ytype)})
    missing = [ytype for ytype, _, _ in ANNUAL_ITEMS + QUARTERLY_ITEMS + TRAILING_ITEMS if not by_type.get(ytype)]
    return {
        "annual": annual,
        "quarterly": quarterly,
        "trailing": {"date": trailing.get("date"), "net_income": trailing.get("net_income"), "equity": trailing.get("equity")} if trailing else {},
        "currency": cur_a or cur_q or cur_t,
        "available_types": available,
        "missing_types": missing,
        "source": SOURCE_YAHOO_FUNDAMENTALS,
        "known_unavailable": list(KNOWN_UNAVAILABLE),
    }
