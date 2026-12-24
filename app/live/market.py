"""NSE clock in IST (hours, holidays) and plain HTTP helpers for the live screen.

Ported from Market Lab (MIT License, Copyright (c) 2026 Market Lab contributors).
See LICENSE_market-lab.txt. AstraMarket changes: data folder comes from the app data
directory, the user agent names AstraMarket, and holiday downloads fail soft.
"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from ..config import default_data_dir

IST = ZoneInfo("Asia/Kolkata")
UA = {"User-Agent": "Mozilla/5.0 (compatible; AstraMarket/0.1; local paper-trading app)"}
_HOL = {"t": 0.0, "days": None}


def data_dir() -> Path:
    """Folder for live data (holidays, saved bars, settings with keys, idea log)."""
    return default_data_dir() / "live"


DATA = data_dir().parent / "lab"      # research, swing and sector files (same data folder as live/)


def get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url: str, timeout: int = 20):  # type: ignore[no-untyped-def]
    return json.loads(get(url, timeout))


def holidays() -> set[str]:
    """NSE trading holidays from NSE's public list, refreshed once a week. Fails soft."""
    holi = data_dir() / "holidays.json"
    cached = None
    try:
        cached = json.loads(holi.read_text())
        if time.time() - cached["fetched"] < 7 * 86400:
            return set(cached["days"])
    except Exception:
        cached = None
    if _HOL["days"] is not None and time.time() - _HOL["t"] < 600:
        return set(_HOL["days"])
    try:
        rows = get_json("https://www.nseindia.com/api/holiday-master?type=trading", 4).get("CM", [])
        days = sorted({datetime.strptime(r["tradingDate"], "%d-%b-%Y").date().isoformat() for r in rows})
        holi.parent.mkdir(parents=True, exist_ok=True)
        holi.write_text(json.dumps({"days": days, "fetched": time.time()}), encoding="utf-8")
        _HOL.update(t=time.time(), days=set(days))
        return set(days)
    except Exception:
        days = set(cached["days"]) if cached else set()
        _HOL.update(t=time.time(), days=days)
        return days


def now_ist() -> datetime:
    return datetime.now(IST)


def is_trading_day(d, hol=None) -> bool:  # type: ignore[no-untyped-def]
    return d.weekday() < 5 and d.isoformat() not in (hol if hol is not None else holidays())


def market_status(t=None) -> str:  # type: ignore[no-untyped-def]
    t = t or now_ist()
    m = t.hour * 60 + t.minute
    if not is_trading_day(t.date()):
        return "closed"
    if m < 555:
        return "pre-open" if m >= 540 else "closed"
    return "open" if m < 930 else "closed"


def is_open() -> bool:
    return market_status() == "open"


def session_minutes(idx) -> tuple:  # type: ignore[no-untyped-def]
    """Minutes since 09:15 IST for a UTC index, and each bar's IST date."""
    lt = idx.tz_convert(IST)
    return (lt.hour - 9) * 60 + lt.minute - 15, pd.Index(lt.date)


def minute_now() -> int:
    t = now_ist()
    return t.hour * 60 + t.minute - 555
