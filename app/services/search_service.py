"""Universal search: instruments, sectors, mutual funds, IPOs and app pages, with suggestions."""

from __future__ import annotations

import json
from typing import Any

from . import ipo_service, mutual_fund_service

PAGES: list[dict[str, str]] = [
    {"label": "Compare stocks", "keywords": "compare comparison vs peer", "href": "#/compare"},
    {"label": "AI Stock Picks", "keywords": "picks recommendations buy watch avoid ai stock picks", "href": "#/picks"},
    {"label": "Pick Performance", "keywords": "performance tracking win rate picks history", "href": "#/pick-performance"},
    {"label": "All Stocks", "keywords": "stocks all stocks nse companies explorer", "href": "#/stocks"},
    {"label": "ETFs", "keywords": "etf exchange traded fund niftybees goldbees", "href": "#/etfs"},
    {"label": "Mutual Funds", "keywords": "mutual funds mf sip nav amfi", "href": "#/funds"},
    {"label": "Indices", "keywords": "indices nifty bank nifty sensex index", "href": "#/indices"},
    {"label": "Cryptocurrency", "keywords": "crypto bitcoin ethereum solana xrp", "href": "#/crypto"},
    {"label": "Movers and Trending", "keywords": "gainers losers most active trending movers", "href": "#/movers"},
    {"label": "Dividend Stocks", "keywords": "dividend yield income stocks", "href": "#/dividends"},
    {"label": "High-Growth Companies", "keywords": "growth high growth companies", "href": "#/high-growth"},
    {"label": "Value Stocks", "keywords": "value undervalued cheap pe pb", "href": "#/value"},
    {"label": "IPO and New Listings", "keywords": "ipo new listing upcoming issue", "href": "#/ipo"},
    {"label": "Sector Analysis", "keywords": "sectors industries sector analysis", "href": "#/sectors"},
    {"label": "Market Screener", "keywords": "screener filter screen", "href": "#/screener"},
    {"label": "Market Lab", "keywords": "lab regime volatility breakouts", "href": "#/lab"},
    {"label": "News and Sentiment", "keywords": "news headlines sentiment", "href": "#/news"},
    {"label": "AI Intelligence", "keywords": "ai views scores analysis", "href": "#/ai"},
    {"label": "Model Performance", "keywords": "models forecasts accuracy replay", "href": "#/models"},
    {"label": "Paper Trading", "keywords": "paper trading simulated orders", "href": "#/paper"},
    {"label": "Portfolio and Holdings", "keywords": "portfolio holdings my stocks", "href": "#/portfolio"},
    {"label": "Watchlists", "keywords": "watchlist saved list", "href": "#/watchlists"},
    {"label": "Data Sources and Coverage", "keywords": "data providers coverage sources limits", "href": "#/coverage"},
    {"label": "Settings and Profile", "keywords": "settings profile cash risk backup", "href": "#/settings"},
]


def _instrument_href(row: dict[str, Any]) -> str:
    return "#/asset/" + row["id"]


def universal_search(db: Any, query: str, limit: int = 8) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"query": q, "groups": [], "results": [], "total": 0}
    like = f"%{q}%"
    groups: list[dict[str, Any]] = []

    # Instruments: symbol prefix first, then name or sector match.
    rows = db.query(
        """
        SELECT i.id, i.symbol, i.name, i.market, i.sector, i.metadata_json,
               (SELECT c.close FROM candles c WHERE c.instrument_id=i.id AND c.timeframe='1d' ORDER BY c.open_time DESC LIMIT 1) AS price,
               (SELECT c.open_time FROM candles c WHERE c.instrument_id=i.id AND c.timeframe='1d' ORDER BY c.open_time DESC LIMIT 1) AS as_of
        FROM instruments i
        WHERE i.symbol LIKE ? OR i.name LIKE ? OR i.sector LIKE ?
        ORDER BY CASE WHEN upper(i.symbol)=upper(?) THEN 0 WHEN upper(i.symbol) LIKE upper(?) THEN 1 WHEN upper(i.name) LIKE upper(?) THEN 2 ELSE 3 END, i.symbol
        LIMIT ?
        """,
        (like, like, like, q, q + "%", q + "%", limit * 2),
    )
    inst_items: list[dict[str, Any]] = []
    for r in rows:
        meta = json.loads(r.pop("metadata_json") or "{}")
        cls = meta.get("asset_class") or ("CRYPTO" if r["market"] == "CRYPTO" else "STOCK")
        if meta.get("demo"):
            continue
        label = {"STOCK": "Stock", "ETF": "ETF", "INDEX": "Index", "CRYPTO": "Crypto"}.get(cls, cls)
        inst_items.append(
            {
                "id": r["id"],
                "symbol": r["symbol"],
                "name": r["name"],
                "asset_class": cls,
                "type": cls,
                "label": r["symbol"],
                "sub": f"{label} | {r['name']}" + (f" | {r['sector']}" if r.get("sector") else ""),
                "href": "#/asset/" + r["id"],
                "price": r.get("price"),
                "as_of": str(r.get("as_of") or "")[:10] or None,
            }
        )
        if len(inst_items) >= limit * 2:
            break
    if inst_items:
        groups.append({"key": "instruments", "title": "Stocks, ETFs, indices and crypto", "items": inst_items[: limit * 2]})

    # Sectors.
    sec_rows = db.query(
        """
        SELECT i.sector AS sector, COUNT(*) AS n
        FROM instruments i
        WHERE i.sector IS NOT NULL AND i.sector <> '' AND i.metadata_json LIKE '%"asset_class": "STOCK"%'
          AND (i.sector LIKE ? OR ? = '')
        GROUP BY i.sector ORDER BY CASE WHEN lower(i.sector) LIKE lower(?) THEN 0 ELSE 1 END, i.sector LIMIT ?
        """,
        (like, q, q + "%", limit),
    )
    if sec_rows:
        groups.append(
            {
                "key": "sectors",
                "title": "Sectors and industries",
                "items": [{"type": "SECTOR", "label": s["sector"], "sub": f"Sector | {s['n']} supported stocks", "href": "#/sectors"} for s in sec_rows],
            }
        )

    # Mutual funds (only when a NAV snapshot exists).
    mf = mutual_fund_service.list_funds(db, {"q": q, "limit": min(limit, 5)})
    if mf["funds"]:
        groups.append(
            {
                "key": "mutual_funds",
                "title": "Mutual funds (latest NAV from AMFI)",
                "items": [
                    {"type": "FUND", "label": f["name"], "sub": f"{f['plan'] or ''} {f['option'] or ''} | {f['amc']} | NAV {f['nav']}", "href": "#/funds?code=" + f["code"], "meta": f.get("nav_date")}
                    for f in mf["funds"]
                ],
            }
        )

    # IPOs.
    ipo_rows = db.query("SELECT id, symbol, company_name, status, issue_price FROM ipo_issues WHERE company_name LIKE ? OR COALESCE(symbol,'') LIKE ? ORDER BY company_name LIMIT ?", (like, like, limit))
    if ipo_rows:
        groups.append(
            {
                "key": "ipos",
                "title": "IPOs and new listings",
                "items": [{"type": "IPO", "label": r["company_name"], "sub": f"IPO | {r.get('status') or ''} | {r.get('issue_price') or 'Price band not listed'}", "href": "#/ipo"} for r in ipo_rows],
            }
        )

    ql = q.lower()
    page_hits = [p for p in PAGES if ql in p["label"].lower() or any(ql in k or ql in p["label"].lower() for k in p["keywords"].split())]
    if page_hits:
        groups.append({"key": "pages", "title": "Pages and tools", "items": [{"type": "PAGE", "label": p["label"], "sub": "Open page", "href": p["href"]} for p in page_hits[:limit]]})

    total = sum(len(g["items"]) for g in groups)
    return {
        "query": q,
        "groups": groups,
        "total": total,
        "results": [it for it in inst_items],
        "note": "Search covers stored instruments, sectors, mutual funds with a stored AMFI snapshot, IPOs and app pages.",
    }


def suggestions(db: Any) -> dict[str, Any]:
    """Trending tickers and quick links shown when the search box is empty."""
    inst = []
    try:
        from . import screener_service

        rows = [r for r in screener_service.enrich_instruments(db) if r.get("asset_class") == "STOCK" and r.get("price") is not None and not r.get("demo")]
        scored = sorted(rows, key=lambda r: -(float(r.get("volume_z") or 0) * 1.5 + abs(float(r.get("change_pct") or 0)) + abs(float(r.get("return_1w_pct") or 0)) / 2))[:8]
        inst = [
            {"label": r["symbol"], "sub": r["name"], "href": "#/asset/" + r["id"], "price": r.get("price"), "change_pct": r.get("change_pct"), "type": r.get("asset_class")}
            for r in scored
        ]
    except Exception:
        inst = []
    quick = [
        {"label": "AI Stock Picks", "href": "#/picks"},
        {"label": "Compare stocks", "href": "#/compare"},
        {"label": "Top gainers and losers", "href": "#/movers"},
        {"label": "Mutual funds", "href": "#/funds"},
        {"label": "IPO and new listings", "href": "#/ipo"},
    ]
    return {
        "trending": inst,
        "trending_note": "Ranked from real stored volume spikes and recent price moves. Not a forecast.",
        "quick_links": quick,
        "coverage": {"funds": mutual_fund_service.meta(db)["available"], "ipos": ipo_service.list_ipos(db)["available"]},
    }
