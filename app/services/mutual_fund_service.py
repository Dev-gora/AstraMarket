"""Mutual fund service: AMFI NAVAll snapshot (latest NAV only) with search and filters."""

from __future__ import annotations

from typing import Any

from ..adapters.data import amfi as amfi_adapter
from ..adapters.data.http_client import GuardedHttpClient
from ..core.models import iso, utcnow

NAVALL_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
SOURCE = amfi_adapter.SOURCE_AMFI
NOTE = (
    "Mutual fund data comes from the public AMFI NAVAll file (portal.amfiindia.com). It holds the latest declared "
    "NAV for open-ended schemes. Historical NAV, returns, portfolio holdings and fund recommendations are not "
    "loaded. The AMFI site certificate could not be verified with the local trust store, so this source is "
    "fetched with certificate verification disabled."
)


def refresh_mutual_funds(db: Any, *, client: GuardedHttpClient | None = None, now: Any = None) -> dict[str, Any]:
    now = now or utcnow()
    own = client is None
    client = client or GuardedHttpClient(timeout=90.0, max_retries=2, verify=False)
    try:
        resp = client.get(NAVALL_URL)
        parsed = amfi_adapter.parse_navall(resp.text)
    finally:
        if own:
            client.close()
    rows = parsed["schemes"]
    if not rows:
        raise ValueError("The AMFI file had no usable scheme rows.")
    fetched_at = iso(now)
    with db.transaction() as conn:
        conn.execute("DELETE FROM mutual_funds")
        conn.executemany(
            "INSERT OR REPLACE INTO mutual_funds (code, amc, category, scheme_type, name, plan, option, nav, nav_date, isin, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(r["code"], r["amc"], r["category"], r["scheme_type"], r["name"], r["plan"], r["option"], r["nav"], r["nav_date"], r["isin"], fetched_at) for r in rows],
        )
        conn.execute(
            "INSERT INTO mutual_fund_meta (id, source, nav_date, schemes, fetched_at) VALUES ('main',?,?,?,?) ON CONFLICT(id) DO UPDATE SET source=excluded.source, nav_date=excluded.nav_date, schemes=excluded.schemes, fetched_at=excluded.fetched_at",
            (SOURCE, parsed["latest_date"], len(rows), fetched_at),
        )
    return {
        "status": "DONE",
        "schemes": len(rows),
        "nav_date": parsed["latest_date"],
        "sections": parsed["sections"],
        "fetched_at": fetched_at,
        "note": NOTE,
    }


def meta(db: Any) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM mutual_fund_meta WHERE id='main'")
    count = db.query_one("SELECT COUNT(*) AS c FROM mutual_funds")
    total = int(count["c"]) if count else 0
    if not row or not total:
        return {"available": False, "schemes": 0, "note": "No mutual fund NAV snapshot is stored yet. Press Refresh mutual funds (or run scripts/refresh_research_data.py) to download the public AMFI NAV file."}
    return {
        "available": True,
        "source": SOURCE,
        "nav_date": row.get("nav_date"),
        "schemes": total,
        "fetched_at": row.get("fetched_at"),
        "note": NOTE,
    }


def list_funds(db: Any, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    f = filters or {}
    where: list[str] = []
    params: list[Any] = []
    if f.get("q"):
        like = f"%{str(f['q']).strip()}%"
        where.append("(name LIKE ? OR amc LIKE ? OR category LIKE ? OR code = ?)")
        params.extend([like, like, like, str(f["q"]).strip()])
    if f.get("category"):
        where.append("category = ?")
        params.append(f["category"])
    if f.get("amc"):
        where.append("amc = ?")
        params.append(f["amc"])
    if f.get("plan"):
        where.append("plan = ?")
        params.append(f["plan"])
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = db.query_one(f"SELECT COUNT(*) AS c FROM mutual_funds{clause}", tuple(params))["c"]
    limit = max(1, min(int(f.get("limit") or 100), 500))
    offset = max(0, int(f.get("offset") or 0))
    rows = db.query(
        f"SELECT code, amc, category, scheme_type, name, plan, option, nav, nav_date, isin FROM mutual_funds{clause} ORDER BY name, plan, option LIMIT ? OFFSET ?",
        tuple(params + [limit, offset]),
    )
    cats = [r["category"] for r in db.query("SELECT DISTINCT category FROM mutual_funds ORDER BY category") if r.get("category")]
    amcs = [r["amc"] for r in db.query("SELECT DISTINCT amc FROM mutual_funds ORDER BY amc") if r.get("amc")]
    plans = [r["plan"] for r in db.query("SELECT DISTINCT plan FROM mutual_funds ORDER BY plan") if r.get("plan")]
    return {
        "meta": meta(db),
        "funds": rows,
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "filters": {"categories": cats, "amcs": amcs, "plans": plans},
    }


def fund_detail(db: Any, code: str) -> dict[str, Any] | None:
    row = db.query_one("SELECT code, amc, category, scheme_type, name, plan, option, nav, nav_date, isin, fetched_at FROM mutual_funds WHERE code=?", (code,))
    if not row:
        return None
    return {
        "fund": row,
        "meta": meta(db),
        "limitations": [
            "Latest NAV only. Historical NAV and returns are not loaded, so no return, risk or AI rating is shown.",
            "Expense ratio, fund manager, AUM, portfolio holdings and benchmark are not in the AMFI NAV file.",
            "A mutual fund is not covered by the stock AI engine or the stock picks engine.",
        ],
    }
