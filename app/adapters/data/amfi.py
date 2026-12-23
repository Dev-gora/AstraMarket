"""AMFI NAVAll.txt parser (Association of Mutual Funds in India, public daily NAV file).

The file lists scheme sections (category headings), AMC names and scheme rows:
Scheme Code;ISIN Div Payout/Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;NAV;Date
Only open-ended schemes with a numeric NAV are kept. Latest NAV only; no history here.
"""

from __future__ import annotations

import re
from typing import Any

SOURCE_AMFI = "AMFI_NAVALL"
_HEADING = re.compile(r"^(Open Ended Schemes|Close Ended Schemes|Interval Fund Schemes)\s*\((.*)\)\s*$")


def parse_navall(text: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    sections_seen = 0
    scheme_type: str | None = None
    category: str | None = None
    amc: str | None = None
    latest_date: str | None = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _HEADING.match(line)
        if m:
            scheme_type = m.group(1).strip()
            category = m.group(2).strip()
            amc = None
            sections_seen += 1
            continue
        if ";" not in line:
            # Non-row line: AMC name (for example "Axis Mutual Fund") or a file title.
            if scheme_type and line and not line.lower().startswith(("scheme code", "net asset value")):
                amc = line
            continue
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 8 or parts[0].lower().startswith("scheme code"):
            continue
        code, isin_growth, isin_reinvest, name, plan, option, nav_text, nav_date = parts[:8]
        if not code.isdigit() or scheme_type != "Open Ended Schemes":
            continue
        try:
            nav = float(nav_text)
        except ValueError:
            continue
        if nav <= 0:
            continue
        isin = None
        for cand in (isin_growth, isin_reinvest):
            if cand and cand != "-" and cand.upper().startswith("INF"):
                isin = cand.upper()
                break
        rows.append(
            {
                "code": code,
                "amc": amc or "Unknown AMC",
                "category": category or "Other",
                "scheme_type": scheme_type,
                "name": name,
                "plan": plan or None,
                "option": option or None,
                "nav": f"{nav:.4f}",
                "nav_date": nav_date or None,
                "isin": isin,
            }
        )
        if nav_date and (latest_date is None or nav_date == latest_date):
            latest_date = nav_date
    return {"schemes": rows, "sections": sections_seen, "latest_date": latest_date, "source": SOURCE_AMFI}
