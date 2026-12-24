"""Live-screen replay: rebuild the tape for a past session, minute by minute, from saved 5-minute bars.

Ported from Market Lab (MIT License, Copyright (c) 2026 Market Lab contributors), sm/replay.py.
See LICENSE_market-lab.txt. AstraMarket changes: a bundled sample of two real NSE sessions
(Yahoo Finance 5-minute bars for 32 F&O stocks and the three indices) is used when no saved bars
exist on this computer, so Replay works on a fresh clone and while the market is closed.
Volume is kept, so VWAP and a buying/selling pressure estimate are available in replay.

Your own saved bars live in <data folder>/live/bars/{5m,1d}/*.pkl (see scripts/fetch_replay_bars.py).
A replay frame has the same shape as the live snapshot, so the Live screen draws it with the same code.
"""

from __future__ import annotations

import gzip
import json
import threading
from collections import OrderedDict
from datetime import date as Date
from pathlib import Path

import numpy as np
import pandas as pd

from . import feed as F
from . import market as M
from . import smc

SAMPLE = Path(__file__).resolve().parent / "sample" / "replay_bars.json.gz"
IDX = ("NIFTY", "BANKNIFTY", "SENSEX")
_DAY: OrderedDict = OrderedDict()           # date -> prepared day (a few kept)
_FRAME: OrderedDict = OrderedDict()         # (date, minute) -> frame
LOCK = threading.Lock()
_SAMPLE: dict = {"loaded": False, "b5": {}, "b1": {}, "meta": {}, "industry": {}, "dates": []}


def _bars_dir() -> Path:
    return M.data_dir() / "bars"


def _sample() -> dict:
    if _SAMPLE["loaded"]:
        return _SAMPLE
    with LOCK:
        if _SAMPLE["loaded"]:
            return _SAMPLE
        try:
            raw = json.loads(gzip.decompress(SAMPLE.read_bytes()))
        except Exception:
            raw = {}
        _SAMPLE["dates"] = list(raw.get("dates") or [])
        _SAMPLE["industry"] = dict(raw.get("industry") or {})
        _SAMPLE["meta"] = {s: {"name": n, "value_cr": None, "ffmc": 0} for s, n in (raw.get("names") or {}).items()}
        for s, rows in (raw.get("bars5") or {}).items():
            df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
            idx = pd.DatetimeIndex(pd.to_datetime(df.pop("ts"), unit="s", utc=True)).tz_convert(M.IST)
            df.index = idx
            _SAMPLE["b5"][s] = df.astype(float)
        for s, rows in (raw.get("bars1d") or {}).items():
            df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"]).set_index("date")
            df.index = pd.DatetimeIndex(pd.to_datetime(df.index)).tz_localize(M.IST)
            _SAMPLE["b1"][s] = df.astype(float)
        _SAMPLE["loaded"] = True
    return _SAMPLE


def _load(sym: str, tf: str):  # type: ignore[no-untyped-def]
    p = _bars_dir() / tf / f"{sym}.pkl"
    if p.exists():
        try:
            return pd.read_pickle(p)
        except Exception:
            pass
    S = _sample()
    key = "b5" if tf == "5m" else "b1" if tf == "1d" else None
    return S[key].get(sym) if key else None


def dates() -> list[str]:
    """Sessions that can be replayed: every complete day in saved 5-minute bars (or the bundled sample), newest first."""
    cnt: dict = {}

    def add(df) -> None:  # type: ignore[no-untyped-def]
        try:
            for d, c in pd.Series(1, index=df.index.date).groupby(df.index.date).sum().items():
                cnt[d] = max(cnt.get(d, 0), int(c))
        except Exception:
            pass

    folder = _bars_dir() / "5m"
    if folder.exists():
        for p in folder.glob("*.pkl"):
            try:
                add(pd.read_pickle(p))
            except Exception:
                continue
    for df in _sample()["b5"].values():
        add(df)
    today = M.now_ist().date()
    out = [d for d, c in cnt.items() if c >= 60 and not (d == today and M.is_open())]
    return [d.isoformat() for d in sorted(out, reverse=True)]


def _minutes(idx):  # type: ignore[no-untyped-def]
    lt = idx.tz_convert(M.IST)
    return (lt.hour - 9) * 60 + lt.minute - 15


def _prep(day: str) -> dict:
    """Everything about one session that does not depend on the replay minute."""
    with LOCK:
        if day in _DAY:
            _DAY.move_to_end(day)
            return _DAY[day]
    d0 = Date.fromisoformat(day)
    S = _sample()
    meta = F.STATE.get("meta") or S["meta"]
    syms = list(meta) or [p.stem for p in (_bars_dir() / "5m").glob("*.pkl") if p.stem not in IDX] or list(S["b5"])
    out = {}
    for s in syms + list(IDX):
        b5, b1 = _load(s, "5m"), _load(s, "1d")
        if b5 is None or not len(b5):
            continue
        dd = b5[b5.index.date == d0]
        if len(dd) < 3:
            continue
        dd = dd[~dd.index.duplicated()].sort_index()
        m = np.asarray(_minutes(dd.index))
        prev = pdh = pdl = rng = vol_avg = None
        if b1 is not None and len(b1):
            past = b1[b1.index.date < d0].tail(25)
            if len(past):
                prev, pdh, pdl = float(past["close"].iloc[-1]), float(past["high"].iloc[-1]), float(past["low"].iloc[-1])
                r = ((past["high"] - past["low"]) / past["close"] * 100).tail(20)
                rng = float(r.mean()) if len(r) >= 5 else None
                if "volume" in past:
                    v = past["volume"].fillna(0).tail(20)
                    vol_avg = float(v.mean()) if float(v.mean()) > 0 else None
        if prev is None:                                          # fall back to the last 5-minute close before the day
            before = b5[b5.index.date < d0]
            prev = float(before["close"].iloc[-1]) if len(before) else None
        bars = dd[["open", "high", "low", "close"]].astype(float).copy()
        bars["volume"] = dd["volume"].astype(float).fillna(0.0) if "volume" in dd else 0.0
        out[s] = {"bars": bars, "m": m, "ts": np.asarray([int(t.timestamp()) for t in dd.index]), "open": float(dd["open"].iloc[0]),
                  "prev": prev, "pdh": pdh, "pdl": pdl, "range": rng, "vol_avg": vol_avg}
    with LOCK:
        _DAY[day] = out
        while len(_DAY) > 4:
            _DAY.popitem(last=False)
    return out


def _upto(x, minute):  # type: ignore[no-untyped-def]
    """Bars that have closed by `minute` (a 5-minute bar starting at k closes at k+5)."""
    keep = x["m"] + 5 <= max(minute, 5)
    return x["bars"][keep], x["m"][keep], x["ts"][keep]


def _path(bars, mins, base):  # type: ignore[no-untyped-def]
    if not len(bars) or not base:
        return []
    pts = [[0, round((float(bars["open"].iloc[0]) / base - 1) * 100, 3)]]
    pts += [[int(min(375, k + 5)), round((float(c) / base - 1) * 100, 3)] for k, c in zip(mins, bars["close"].values)]
    return pts


def frame(day: str, minute: int) -> dict:
    minute = int(max(5, min(375, (int(minute) // 5) * 5)))
    key = (day, minute)
    with LOCK:
        if key in _FRAME:
            _FRAME.move_to_end(key)
            return _FRAME[key]
    P = _prep(day)
    S = _sample()
    meta = F.STATE.get("meta") or S["meta"]
    ind = F.STATE.get("industry") or S["industry"]
    stocks = {}
    for s, x in P.items():
        if s in IDX:
            continue
        b, mins, _ = _upto(x, minute)
        if not len(b) or not x["prev"]:
            continue
        ltp, opn = float(b["close"].iloc[-1]), x["open"]
        fo = (ltp / opn - 1) * 100
        nm = (meta.get(s) or {}).get("name") or s
        p = _path(b, mins, opn)
        bars4 = [[round(float(v), 2) for v in r] for r in b[["open", "high", "low", "close"]].values]
        vol = [float(v) for v in b["volume"].values]
        vol_cum = float(sum(vol))
        row = {"sym": s, "name": nm, "sector": F.sector_of(s, ind.get(s, "")), "ltp": round(ltp, 2),
               "pct": round((ltp / x["prev"] - 1) * 100, 2), "from_open": round(fo, 2), "disp": round(fo / (x["range"] or 2.0), 2),
               "path": p, "value_cr": round(vol_cum * ltp / 1e7, 1) if vol_cum else None, "ffmc": (meta.get(s) or {}).get("ffmc", 0),
               "vol": round(vol_cum, 0), "vol_ratio": round(vol_cum / x["vol_avg"], 2) if x.get("vol_avg") and vol_cum else None,
               "press": F.press_split(bars4, vol), "bars": bars4, "read": None,
               "trail": next((v for mm, v in reversed(p) if mm <= minute - 15), None)}
        if x["pdh"]:
            hi, lo = float(b["high"].max()), float(b["low"].min())
            row["pdh"], row["pdl"] = round(x["pdh"], 2), round(x["pdl"], 2)
            row["liq"] = [k for k, hit in (("PDH", hi > x["pdh"]), ("PDL", lo < x["pdl"])) if hit]
        stocks[s] = row
    bull = sorted([r for r in stocks.values() if r["from_open"] > 0], key=lambda r: -r["disp"])
    bear = sorted([r for r in stocks.values() if r["from_open"] <= 0], key=lambda r: r["disp"])
    for side, lst in (("bull", bull), ("bear", bear)):
        for i, r in enumerate(lst):
            r["rank"], r["side"] = i + 1, side
    # structure for the 10 strongest and 10 weakest stocks (the idea candidates); the slow part of a frame
    for r in bull[:10] + bear[:10]:
        b, _, _ = _upto(P[r["sym"]], minute)
        rd = F._read(b)
        r["read"] = rd and {k: rd[k] for k in ("struct", "ob", "fvg", "ev", "atr", "vwap", "buyers")}
    idx = {}
    for k in IDX:
        x = P.get(k)
        if not x:
            continue
        b, mins, _ = _upto(x, minute)
        if not len(b):
            continue
        ltp = float(b["close"].iloc[-1])
        rd = F._read(b)
        idx[k] = {"ltp": round(ltp, 2), "pct": round((ltp / x["prev"] - 1) * 100, 2) if x["prev"] else None,
                  "from_open": round((ltp / x["open"] - 1) * 100, 2), "path": _path(b, mins, x["open"]),
                  "bars": [[round(float(v), 2) for v in r] for r in b[["open", "high", "low", "close"]].values],
                  "read": rd and {kk: rd[kk] for kk in ("struct", "ob", "fvg", "ev", "atr", "vwap")},
                  "expiry": None, "delay": None}
    rows = list(stocks.values())
    secs: dict[str, list] = {}
    for r in rows:
        secs.setdefault(r["sector"], []).append(r)
    sectors = sorted([{"name": k, "pct": round(float(np.mean([r["pct"] for r in v])), 2), "up": sum(r["pct"] > 0 for r in v),
                       "down": sum(r["pct"] < 0 for r in v), "n": len(v)} for k, v in secs.items()], key=lambda s: -s["pct"])
    hh, mm = divmod(555 + minute, 60)
    out = {"time": f"{day}T{hh:02d}:{mm:02d}:00+05:30", "market": "replay", "replay": {"date": day, "minute": minute},
           "errors": 0, "indices": idx, "stocks": rows, "sectors": sectors,
           "bull": [r["sym"] for r in bull], "bear": [r["sym"] for r in bear]}
    with LOCK:
        _FRAME[key] = out
        while len(_FRAME) > 160:
            _FRAME.popitem(last=False)
    return out


def chart(day: str, minute: int, sym: str) -> dict:
    """5-minute candles up to `minute` for one symbol from saved bars, with the smart-money read."""
    minute = int(max(5, min(375, (int(minute) // 5) * 5)))
    try:
        P = _prep(day)
    except Exception:
        return {"error": "That replay date is not valid."}
    x = P.get(sym)
    if x is None:
        return {"error": "No saved bars for this stock in this session."}
    b, _, ts = _upto(x, minute)
    if not len(b):
        return {"error": "No bars yet at this time."}
    idx = pd.DatetimeIndex(pd.to_datetime(ts, unit="s", utc=True))
    df = pd.DataFrame({"open": b["open"].values, "high": b["high"].values, "low": b["low"].values, "close": b["close"].values,
                       "volume": b["volume"].values}, index=idx).astype(float)
    rd = smc.read(df, 2, None) if len(df) >= 10 else None
    candles = [{"time": int(tsec), "open": round(float(r.open), 2), "high": round(float(r.high), 2), "low": round(float(r.low), 2),
                "close": round(float(r.close), 2), "volume": round(float(r.volume), 0)} for tsec, (_, r) in zip(ts, df.iterrows())]
    return {"sym": sym, "tf": "5m", "ltp": round(float(b["close"].iloc[-1]), 2), "prev": x["prev"], "candles": candles, "read": rd}
