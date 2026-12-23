"""IPO service: upcoming and current NSE issues from the public NSE IPO API."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..adapters.data import nse
from ..adapters.data.http_client import GuardedHttpClient
from ..core.models import iso, utcnow

IPO_URL = "https://www.nseindia.com/api/all-upcoming-issues?category=ipo"
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
}
SOURCE = "NSE_IPO"
# The NSE endpoint redirects from www.nseindia.com to www.nseindia.in; both are on the allowed host list.
NOTE = (
    "IPO rows come from the public NSE all-upcoming-issues API at the last refresh. NSE lists only current and "
    "upcoming issues. Grey-market premium, subscription figures and allotment details are not loaded. "
    "New listings are stocks whose first stored daily bar is recent."
)


def refresh_ipos(db: Any, *, client: GuardedHttpClient | None = None, now: Any = None) -> dict[str, Any]:
    now = now or utcnow()
    own = client is None
    client = client or GuardedHttpClient(timeout=20.0, max_retries=2, follow_redirects=True)
    try:
        resp = client.get(IPO_URL, headers=HEADERS)
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ValueError("The IPO source returned a non-JSON reply.") from exc
        rows = nse.parse_ipo_list(payload)
    finally:
        if own:
            client.close()
    fetched_at = iso(now)
    with db.transaction() as conn:
        conn.execute("DELETE FROM ipo_issues")
        for r in rows:
            ident = "ipo_" + hashlib.sha1((r["company_name"] + "|" + (r["symbol"] or "")).encode("utf-8")).hexdigest()[:14]
            conn.execute(
                "INSERT OR REPLACE INTO ipo_issues (id, symbol, company_name, status, issue_price, issue_size, issue_type, segment, start_date, end_date, raw_json, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (ident, r["symbol"], r["company_name"], r["status"], r["issue_price"], r["issue_size"], r["issue_type"], r["segment"], r["start_date"], r["end_date"], json.dumps(r["raw"]), fetched_at),
            )
    return {"status": "DONE", "issues": len(rows), "fetched_at": fetched_at, "note": NOTE}


def list_ipos(db: Any) -> dict[str, Any]:
    rows = db.query("SELECT id, symbol, company_name, status, issue_price, issue_size, issue_type, segment, start_date, end_date, fetched_at FROM ipo_issues ORDER BY COALESCE(start_date, ''), company_name")
    fetched_at = rows[0]["fetched_at"] if rows else None
    return {"issues": rows, "count": len(rows), "fetched_at": fetched_at, "available": bool(rows), "source": SOURCE, "note": NOTE}
