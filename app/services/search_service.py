"""Universal search: instruments, sectors and app pages, with suggestions."""

from __future__ import annotations

import json
from typing import Any

PAGES: list[dict[str, str]] = [
    {"label": "Live", "keywords": "live intraday now home ideas market open most traded f&o board replay", "href": "#/live"},
    {"label": "Today", "keywords": "today market now home dashboard movers sectors", "href": "#/today"},
    {"label": "AI Stock Picks", "keywords": "picks recommendations buy watch avoid ai stock picks", "href": "#/today/picks"},
    {"label": "Stocks", "keywords": "stocks all stocks nse companies explorer", "href": "#/stocks"},
    {"label": "Market Screener", "keywords": "screener filter screen", "href": "#/stocks/screener"},
    {"label": "Compare stocks", "keywords": "compare comparison vs peer", "href": "#/stocks/compare"},
    {"label": "Watchlists", "keywords": "watchlist saved list", "href": "#/stocks/watchlists"},
    {"label": "Track record", "keywords": "performance tracking win rate picks history", "href": "#/stocks/performance"},
    {"label": "Intraday and F&O", "keywords": "intraday f&o futures options", "href": "#/intraday"},
    {"label": "My Portfolio", "keywords": "portfolio holdings my stocks", "href": "#/portfolio"},
    {"label": "Learn and Practice", "keywords": "learn practice paper trading guide help", "href": "#/learn"},
    {"label": "Paper Trading", "keywords": "paper trading simulated orders", "href": "#/learn/paper"},
    {"label": "Settings and Profile", "keywords": "settings profile cash risk backup", "href": "#/settings"},
    {"label": "Advanced", "keywords": "advanced models predictions data sources coverage", "href": "#/settings/advanced"},
]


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
        cls = meta.get("asset_class") or ("INDEX" if r["market"] == "IN_INDEX" else "STOCK")
        if meta.get("demo"):
            continue
        label = {"STOCK": "Stock", "ETF": "ETF", "INDEX": "Index"}.get(cls, cls)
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
        groups.append({"key": "instruments", "title": "Stocks and indices", "items": inst_items[: limit * 2]})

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
                "items": [{"type": "SECTOR", "label": s["sector"], "sub": f"Sector | {s['n']} stocks", "href": "#/today"} for s in sec_rows],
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
        "note": "Search covers stored instruments, sectors and app pages.",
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
        {"label": "Live", "href": "#/live"},
        {"label": "Today", "href": "#/today"},
        {"label": "AI Stock Picks", "href": "#/today/picks"},
        {"label": "Stocks", "href": "#/stocks"},
        {"label": "My Portfolio", "href": "#/portfolio"},
    ]
    return {
        "trending": inst,
        "trending_note": "Ranked from real stored volume spikes and recent price moves. Not a forecast.",
        "quick_links": quick,
    }
