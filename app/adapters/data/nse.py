"""NSE public data parsers: UDiFF bhavcopy, equity master, symbol changes.

Sources are official NSE archive files. Parsers are pure; no network here.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ...core.models import Candle, DataValidationError, Instrument
from ...core.money import D

SOURCE_UDIFF = "NSE_UDIFF"
INDIAN_SESSION_UTC_HOUR = 3
INDIAN_SESSION_UTC_MINUTE = 45  # 09:15 IST


def _parse_date(text: str) -> datetime:
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"):
        try:
            d = datetime.strptime(text, fmt)
            return d.replace(hour=INDIAN_SESSION_UTC_HOUR, minute=INDIAN_SESSION_UTC_MINUTE, tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {text!r}")


def parse_udiff_bhavcopy(text: str, source: str = SOURCE_UDIFF) -> dict[str, Any]:
    """Parse an NSE UDiFF daily bhavcopy CSV.

    Returns canonical rows for the EQ series plus quarantined rows with reasons.
    """
    rows: list[dict[str, Any]] = []
    quarantine: list[dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(text))
    required = {"TradDt", "TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol", "TtlTrfVal"}
    if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
        raise ValueError("CSV is not an NSE UDiFF bhavcopy: expected columns are missing")
    for raw in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k is not None}
        symbol = row.get("TckrSymb", "")
        series = row.get("SctySrs", "")
        if series != "EQ":
            continue
        try:
            session = _parse_date(row["TradDt"])
            o, h, low, c = D(row["OpnPric"]), D(row["HghPric"]), D(row["LwPric"]), D(row["ClsPric"])
            vol = D(row["TtlTradgVol"] or "0")
            turnover = D(row["TtlTrfVal"] or "0")
            candle = Candle(open_time=session, open=o, high=h, low=low, close=c, volume=vol, source=source)
            if not symbol:
                raise DataValidationError("MISSING_SYMBOL", "symbol is empty")
            rows.append(
                {
                    "symbol": symbol,
                    "isin": row.get("ISIN") or None,
                    "session_date": row["TradDt"],
                    "candle": candle,
                    "turnover": str(turnover),
                    "source": source,
                }
            )
        except (ValueError, ArithmeticError, DataValidationError, KeyError) as exc:
            quarantine.append({"symbol": symbol, "reason": str(exc), "raw": {k: row.get(k) for k in required}})
    return {"rows": rows, "quarantined": quarantine, "source": source}


def parse_equity_master(text: str, *, tick: Decimal = Decimal("0.05")) -> list[Instrument]:
    """Parse NSE EQUITY_L.csv into stock instruments (EQ series only)."""
    out: list[Instrument] = []
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "SYMBOL" not in [f.strip() for f in reader.fieldnames]:
        raise ValueError("CSV is not an NSE equity master: SYMBOL column is missing")
    for raw in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k is not None}
        if row.get("SERIES") != "EQ":
            continue
        symbol = row["SYMBOL"]
        if not symbol:
            continue
        out.append(
            Instrument(
                id=f"ins_nse_{symbol.replace('&', 'AND').replace('-', '_')}",
                market="IN_STOCK",
                exchange="NSE",
                symbol=symbol,
                name=row.get("NAME OF COMPANY") or symbol,
                currency="INR",
                tick_size=tick,
                qty_step=Decimal("1"),
                min_qty=Decimal("1"),
                metadata={"isin": row.get("ISIN NUMBER"), "listing_date": row.get("DATE OF LISTING"), "source": "NSE_MASTER"},
            )
        )
    return out


def parse_nifty50_list(text: str) -> list[dict[str, str]]:
    """Parse NSE ind_nifty50list.csv into symbol/name/industry rows (current constituents only)."""
    out: list[dict[str, str]] = []
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "Symbol" not in [f.strip() for f in reader.fieldnames]:
        raise ValueError("CSV is not the NSE NIFTY 50 list: Symbol column is missing")
    for raw in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k is not None}
        symbol = row.get("Symbol")
        if not symbol or row.get("Series", "EQ") != "EQ":
            continue
        out.append(
            {
                "symbol": symbol,
                "name": row.get("Company Name") or symbol,
                "industry": row.get("Industry") or "",
                "isin": row.get("ISIN Code") or "",
            }
        )
    return out


def parse_ipo_list(payload: Any) -> list[dict[str, Any]]:
    """Parse the NSE all-upcoming-issues IPO JSON list into normalised rows."""
    if not isinstance(payload, list):
        raise ValueError("Not an NSE IPO list")
    out: list[dict[str, Any]] = []
    for raw in payload:
        if not isinstance(raw, dict):
            continue
        company = str(raw.get("companyName") or "").strip()
        if not company:
            continue
        symbol = str(raw.get("symbol") or "").strip() or None
        out.append(
            {
                "symbol": symbol,
                "company_name": company,
                "status": str(raw.get("status") or "").strip() or None,
                "issue_price": str(raw.get("issuePrice") or "").strip() or None,
                "issue_size": str(raw.get("issueSize") or "").strip() or None,
                "issue_type": str(raw.get("issueType") or "").strip() or None,
                "segment": str(raw.get("segment") or "").strip() or None,
                "start_date": str(raw.get("issueStartDate") or raw.get("orderStartDate") or "").strip() or None,
                "end_date": str(raw.get("issueEndDate") or raw.get("orderEndDate") or "").strip() or None,
                "raw": raw,
            }
        )
    return out


def parse_symbol_changes(text: str) -> list[dict[str, str]]:
    """Parse NSE symbolchange.csv into old/new symbol pairs."""
    out: list[dict[str, str]] = []
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return out
    for raw in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k is not None}
        old = row.get("Old Symbol") or row.get("OLD SYMBOL") or row.get("OldSymbol") or ""
        new = row.get("New Symbol") or row.get("NEW SYMBOL") or row.get("NewSymbol") or ""
        if old and new:
            out.append({"old_symbol": old, "new_symbol": new, "date": row.get("Date of Change") or row.get("DATE") or ""})
    return out
