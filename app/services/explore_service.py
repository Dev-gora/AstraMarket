"""Discovery service: browse all supported instruments, movers, trending, dividends, growth and value screens.

All rows come from stored real data. Screens that need fundamentals list only stocks whose
fundamentals are loaded, and say how many stocks could be checked.
"""

from __future__ import annotations

import json
from typing import Any

from ..core import fundamentals as fb_core
from . import screener_service


def _dividend_yield_map(db: Any, as_of_day: str | None) -> dict[str, float]:
    if not as_of_day:
        return {}
    rows = db.query("SELECT instrument_id, value, ex_date FROM corporate_actions WHERE action_type='DIVIDEND'")
    from datetime import date, timedelta

    end = date.fromisoformat(as_of_day[:10])
    start = (end - timedelta(days=365)).isoformat()
    end_s = end.isoformat()
    totals: dict[str, float] = {}
    for r in rows:
        ex = str(r.get("ex_date") or "")[:10]
        if start <= ex <= end_s:
            try:
                totals[r["instrument_id"]] = totals.get(r["instrument_id"], 0.0) + float(r["value"])
            except (TypeError, ValueError):
                continue
    return totals


def _fundamentals_rows(db: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in db.query("SELECT instrument_id, source, fetched_at, currency, annual_json, quarterly_json, trailing_json, coverage_json FROM fundamentals"):
        out[row["instrument_id"]] = {
            "source": row["source"],
            "fetched_at": row["fetched_at"],
            "currency": row.get("currency"),
            "annual": json.loads(row["annual_json"] or "[]"),
            "quarterly": json.loads(row["quarterly_json"] or "[]"),
            "trailing": json.loads(row["trailing_json"] or "{}"),
            "coverage": json.loads(row["coverage_json"] or "{}"),
        }
    return out


def _decorate(db: Any, rows: list[dict[str, Any]], *, with_fundamentals: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    as_of = max([r.get("as_of") for r in rows if r.get("as_of")], default=None)
    div_map = _dividend_yield_map(db, as_of)
    fund_rows = _fundamentals_rows(db) if with_fundamentals else {}
    loaded = 0
    for r in rows:
        price = r.get("price")
        div_ttm = div_map.get(r["id"])
        r["dividend_yield_pct"] = round(div_ttm / price * 100.0, 2) if (div_ttm and price) else None
        r["dividends_ttm"] = round(div_ttm, 2) if div_ttm else None
        r["volume_value"] = round(price * r["volume"], 0) if price and r.get("volume") else None
        r["pe"] = None
        r["pb"] = None
        r["roe_pct"] = None
        r["debt_to_equity"] = None
        r["market_cap"] = None
        r["net_income_growth_yoy_pct"] = None
        r["earnings_growth_3y_pct"] = None
        r["value_flag"] = None
        r["growth_flag"] = None
        r["fundamentals_status"] = "NOT_LOADED" if r.get("asset_class") == "STOCK" else "NOT_APPLICABLE"
        fd = fund_rows.get(r["id"])
        if fd:
            loaded += 1
            d = fb_core.derive(fd, price=price, dividends_ttm=div_ttm)
            ratios = d["ratios"]
            r["pe"] = ratios.get("pe")
            r["pb"] = ratios.get("pb")
            r["roe_pct"] = ratios.get("roe_pct")
            r["debt_to_equity"] = ratios.get("debt_to_equity")
            r["market_cap"] = ratios.get("market_cap")
            r["net_income_growth_yoy_pct"] = ratios.get("net_income_growth_yoy_pct")
            r["earnings_growth_3y_pct"] = ratios.get("net_income_cagr_3y_pct")
            r["value_flag"] = d["flags"].get("value")
            r["growth_flag"] = d["flags"].get("high_growth")
            r["fundamentals_status"] = "LOADED" if d["available"] else "EMPTY"
        elif r.get("fundamentals_status") == "NOT_LOADED" and r.get("asset_class") == "STOCK":
            pass
    info = {"fundamentals_loaded": len(fund_rows), "stocks_with_fundamentals_in_rows": loaded, "as_of": as_of}
    return rows, info


SORTS: dict[str, Any] = {
    "symbol": lambda r: r.get("symbol") or "",
    "name": lambda r: r.get("name") or "",
    "price": lambda r: r.get("price") if r.get("price") is not None else float("-inf"),
    "change_pct": lambda r: r.get("change_pct") if r.get("change_pct") is not None else float("-inf"),
    "return_1w_pct": lambda r: r.get("return_1w_pct") if r.get("return_1w_pct") is not None else float("-inf"),
    "return_1m_pct": lambda r: r.get("return_1m_pct") if r.get("return_1m_pct") is not None else float("-inf"),
    "return_3m_pct": lambda r: r.get("return_3m_pct") if r.get("return_3m_pct") is not None else float("-inf"),
    "return_1y_pct": lambda r: r.get("return_1y_pct") if r.get("return_1y_pct") is not None else float("-inf"),
    "rsi14": lambda r: r.get("rsi14") if r.get("rsi14") is not None else float("-inf"),
    "volume_value": lambda r: r.get("volume_value") if r.get("volume_value") is not None else float("-inf"),
    "volume_z": lambda r: r.get("volume_z") if r.get("volume_z") is not None else float("-inf"),
    "market_cap": lambda r: r.get("market_cap") if r.get("market_cap") is not None else float("-inf"),
    "pe": lambda r: r.get("pe") if r.get("pe") is not None else float("inf"),
    "pb": lambda r: r.get("pb") if r.get("pb") is not None else float("inf"),
    "roe_pct": lambda r: r.get("roe_pct") if r.get("roe_pct") is not None else float("-inf"),
    "dividend_yield_pct": lambda r: r.get("dividend_yield_pct") if r.get("dividend_yield_pct") is not None else float("-inf"),
    "net_income_growth_yoy_pct": lambda r: r.get("net_income_growth_yoy_pct") if r.get("net_income_growth_yoy_pct") is not None else float("-inf"),
    "score": lambda r: r.get("score") if r.get("score") is not None else float("-inf"),
}

VIEWS: dict[str, dict[str, Any]] = {
    "stocks": {"title": "All Supported Stocks", "subtitle": "Every Indian stock with stored daily prices and AI analysis. Not only AI-recommended names.", "classes": ["STOCK"]},
    "etfs": {"title": "ETFs", "subtitle": "Exchange traded funds on NSE with real daily prices.", "classes": ["ETF"]},
    "indices": {"title": "Indices", "subtitle": "NSE indices tracked with real daily bars. Indices are benchmarks, not directly traded here.", "classes": ["INDEX"]},
    "crypto": {"title": "Cryptocurrency", "subtitle": "Major coins with daily USD prices from Yahoo. Paper trades use CoinDCX-style costs.", "classes": ["CRYPTO"]},
    "gainers": {"title": "Top Gainers", "subtitle": "Stocks with the largest day gains from stored end-of-day bars.", "classes": ["STOCK"], "default_sort": "change_pct", "preset": "gainers"},
    "losers": {"title": "Top Losers", "subtitle": "Stocks with the largest day falls from stored end-of-day bars.", "classes": ["STOCK"], "default_sort": "change_pct", "default_order": "asc", "preset": "losers"},
    "most_active": {"title": "Most Active Stocks", "subtitle": "Ranked by traded value on the latest stored session (price x volume).", "classes": ["STOCK"], "default_sort": "volume_value"},
    "trending": {"title": "Trending Stocks", "subtitle": "Ranked by a simple score from real volume spikes and recent price moves.", "classes": ["STOCK"], "preset": "trending"},
    "dividends": {"title": "Dividend Stocks", "subtitle": "Stocks that paid cash dividends in the last 12 months, ranked by yield. Before tax; past payouts are not a promise.", "classes": ["STOCK"], "preset": "dividends", "default_sort": "dividend_yield_pct"},
    "high_growth": {"title": "High-Growth Companies", "subtitle": "Stocks with strong reported profit growth. Needs loaded fundamentals.", "classes": ["STOCK"], "preset": "high_growth", "default_sort": "net_income_growth_yoy_pct"},
    "value": {"title": "Value Stocks", "subtitle": "Stocks that pass simple valuation checks on reported data. Not investment advice.", "classes": ["STOCK"], "preset": "value", "default_sort": "pe", "default_order": "asc"},
    "new_listings": {"title": "New Listings", "subtitle": "Stocks whose first stored daily bar is recent.", "classes": ["STOCK"], "preset": "new_listings"},
}


def _trending_score(r: dict[str, Any]) -> float:
    vol_z = max(0.0, min(5.0, float(r.get("volume_z") or 0.0)))
    day = min(4.0, abs(float(r.get("change_pct") or 0.0)) / 1.5)
    week = min(4.0, abs(float(r.get("return_1w_pct") or 0.0)) / 3.0)
    rsi = float(r.get("rsi14") or 50.0)
    extreme = 1.0 if (rsi >= 70 or rsi <= 30) else 0.0
    return round(vol_z * 1.6 + day + week + extreme, 2)


def discover(db: Any, view: str = "stocks", filters: dict[str, Any] | None = None) -> dict[str, Any]:
    f = filters or {}
    key = (view or "stocks").lower()
    spec = VIEWS.get(key)
    if not spec:
        raise ValueError("Unknown discovery view.")
    all_rows = screener_service.enrich_instruments(db)
    classes = spec["classes"]
    rows = [r for r in all_rows if r.get("asset_class") in classes and r.get("price") is not None]
    rows, info = _decorate(db, rows, with_fundamentals=True)
    notes: list[str] = []
    preset = spec.get("preset")
    today = info.get("as_of")

    if preset == "gainers":
        rows = [r for r in rows if r.get("change_pct") is not None]
    elif preset == "losers":
        rows = [r for r in rows if r.get("change_pct") is not None]
    elif preset == "trending":
        for r in rows:
            r["trending_score"] = _trending_score(r)
        notes.append("Trending score = volume spike (z-score) x 1.6 + day move + 1-week move + 1 point if RSI is extreme (70+ or 30-). It is a ranking of real recent activity, not a forecast.")
    elif preset == "dividends":
        rows = [r for r in rows if r.get("dividend_yield_pct") is not None and r["dividend_yield_pct"] > 0]
        notes.append("Dividend yield = cash dividends with ex-date in the last 12 months divided by the last close. It is before tax and is not a promise of future payouts.")
    elif preset == "high_growth":
        rows = [r for r in rows if r.get("growth_flag") is True]
        notes.append("Rule: positive net income and (latest annual net income growth 15% or more, or 3-year net income CAGR 12% or more). Uses reported annual data from Yahoo Finance. Only stocks with loaded fundamentals can appear.")
    elif preset == "value":
        rows = [r for r in rows if r.get("value_flag") is True]
        notes.append("Rule: 0 < P/E <= 25, 0 < P/B <= 4.0, and ROE >= 8% when ROE is available. Uses price x reported EPS/book value. Cheap-looking stocks can be cheap for a good reason; this is not advice. Only stocks with loaded fundamentals can appear.")
    elif preset == "new_listings":
        if today:
            from datetime import date, timedelta

            cutoff = (date.fromisoformat(today[:10]) - timedelta(days=180)).isoformat()
            firsts = {r["instrument_id"]: r["first"] for r in db.query("SELECT instrument_id, MIN(open_time) AS first FROM candles WHERE timeframe='1d' GROUP BY instrument_id") if r.get("first")}
            kept = []
            for r in rows:
                first = str(firsts.get(r["id"]) or "")[:10]
                if first and first >= cutoff:
                    r["first_bar_date"] = first
                    kept.append(r)
            rows = kept
        notes.append("New listings are supported stocks whose first stored daily bar is within the last 180 days. This is not a full IPO calendar list.")
        info["fundamentals_loaded"] = info.get("fundamentals_loaded", 0)

    q = str(f.get("q") or "").strip().lower()
    if q:
        rows = [r for r in rows if q in (str(r.get("symbol", "")) + " " + str(r.get("name", "")) + " " + str(r.get("sector", ""))).lower()]
    sector = str(f.get("sector") or "").strip()
    if sector:
        rows = [r for r in rows if (r.get("sector") or "").lower() == sector.lower()]
    if f.get("min_price") not in (None, ""):
        try:
            mp = float(f["min_price"])
            rows = [r for r in rows if (r.get("price") or 0) >= mp]
        except (TypeError, ValueError):
            pass
    if f.get("max_price") not in (None, ""):
        try:
            xp = float(f["max_price"])
            rows = [r for r in rows if (r.get("price") or 0) <= xp]
        except (TypeError, ValueError):
            pass

    total_before = len(rows)
    if preset == "trending":
        rows.sort(key=lambda r: -float(r.get("trending_score") or 0))
    elif preset == "new_listings":
        rows.sort(key=lambda r: (str(r.get("first_bar_date") or ""), r.get("symbol") or ""), reverse=True)
    sort_key = str(f.get("sort") or spec.get("default_sort") or ("market_cap" if key == "stocks" else "symbol"))
    getter = SORTS.get(sort_key, SORTS["symbol"])
    reverse = str(f.get("order") or spec.get("default_order") or "desc").lower() != "asc"
    if key == "stocks" and not f.get("sort") and getter is SORTS["market_cap"]:
        # Market cap first when fundamentals exist; other stocks go after in symbol order.
        loaded = [r for r in rows if r.get("market_cap") is not None]
        unloaded = [r for r in rows if r.get("market_cap") is None]
        loaded.sort(key=lambda r: -float(r["market_cap"]))
        unloaded.sort(key=lambda r: r.get("symbol") or "")
        rows = loaded + unloaded
    else:
        try:
            rows.sort(key=getter, reverse=reverse)
        except TypeError:
            rows.sort(key=lambda r: str(getter(r)))

    limit = max(1, min(int(f.get("limit") or 100), 1000))
    offset = max(0, int(f.get("offset") or 0))
    if key in ("stocks", "etfs", "indices", "crypto"):
        notes.append("Prices are stored end-of-day bars, not live intraday quotes. AI labels appear only for stocks already analysed by the shared scan; open any asset page for on-demand AI analysis.")
    if key == "indices":
        notes.append("Index levels are not tradeable directly in this app; use index funds or ETFs for exposure.")
    out_rows = rows[offset : offset + limit]
    sectors = sorted({r["sector"] for r in all_rows if r.get("sector") and r.get("asset_class") in classes and r.get("price") is not None})
    universe_total = sum(1 for r in all_rows if r.get("asset_class") in classes and r.get("price") is not None)
    return {
        "view": key,
        "title": spec["title"],
        "subtitle": spec["subtitle"],
        "rows": out_rows,
        "total": total_before,
        "universe_total": universe_total,
        "limit": limit,
        "offset": offset,
        "sort": sort_key,
        "order": "desc" if reverse else "asc",
        "filters": {"sectors": sectors, "sorts": sorted(SORTS.keys())},
        "notes": notes,
        "info": info,
    }


def coverage(db: Any) -> dict[str, Any]:
    """Counts of what is really stored, by asset class and data kind."""
    inst = screener_service.enrich_instruments(db)
    counts = {"STOCK": 0, "ETF": 0, "INDEX": 0, "CRYPTO": 0}
    for r in inst:
        if r.get("price") is not None and r.get("asset_class") in counts:
            counts[r["asset_class"]] += 1
    fund_loaded = db.query_one("SELECT COUNT(*) AS c FROM fundamentals")["c"]
    stock_total = counts["STOCK"]
    mf = db.query_one("SELECT COUNT(*) AS c FROM mutual_funds")["c"]
    ipos = db.query_one("SELECT COUNT(*) AS c FROM ipo_issues")["c"]
    candles = db.query_one("SELECT COUNT(*) AS c FROM candles WHERE source='YAHOO'")["c"]
    return {
        "instruments_with_prices": counts,
        "stock_universe": stock_total,
        "stocks_with_fundamentals": int(fund_loaded),
        "mutual_funds": int(mf),
        "ipos": int(ipos),
        "candles": int(candles),
        "note": "Coverage counts come from the local database right now. They are not claims about the whole Indian market.",
    }
