"""Save 5-minute and daily bars from Yahoo Finance so the Live screen Replay can use more sessions.

The app already ships a small sample of real sessions (app/live/sample/replay_bars.json.gz),
so Replay works on a fresh clone and while the market is closed. Run this script after the close
on a trading day to save more sessions on this computer, in <data folder>/live/bars/.

Prices only. No orders. Internet is needed.

Usage:
    python scripts/fetch_replay_bars.py [--days 60] [--only RELIANCE,TCS]
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.parse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.live import market as M  # noqa: E402

INDEX_YAHOO = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN"}
SAMPLE = ROOT / "app" / "live" / "sample" / "fno_universe.json.gz"


def _symbols(only: list[str] | None = None) -> list[str]:
    raw = json.loads(gzip.decompress(SAMPLE.read_bytes()))
    names = sorted(raw.get("symbols") or {})
    if only:
        wanted = [s.strip().upper() for s in only if s.strip()]
        return wanted
    return list(INDEX_YAHOO) + names


def _fetch(y: str, tf: str, rng: str) -> pd.DataFrame:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(y)}?interval={tf}&range={rng}"
    d = M.get_json(url, 30)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close", "volume")},
                      index=pd.to_datetime(d["timestamp"], unit="s", utc=True)).dropna(subset=["open", "high", "low", "close"])
    df["volume"] = df["volume"].fillna(0)
    return df.astype(float).tz_convert(M.IST)


def main() -> int:
    ap = argparse.ArgumentParser(description="Save 5-minute and daily bars for the Live screen Replay.")
    ap.add_argument("--days", type=int, default=60, help="Days of 5-minute bars to ask Yahoo for (max 60).")
    ap.add_argument("--only", default="", help="Comma-separated symbols, for example RELIANCE,TCS.")
    args = ap.parse_args()
    only = [s for s in args.only.split(",") if s.strip()] or None
    rng5 = f"{max(5, min(60, args.days))}d"
    base = M.data_dir() / "bars"
    (base / "5m").mkdir(parents=True, exist_ok=True)
    (base / "1d").mkdir(parents=True, exist_ok=True)
    syms = _symbols(only)
    saved5 = saved1 = failed = 0
    for sym in syms:
        y = INDEX_YAHOO.get(sym, sym + ".NS")
        try:
            d5 = _fetch(y, "5m", rng5)
            if len(d5):
                d5.to_pickle(base / "5m" / f"{sym}.pkl")
                saved5 += 1
        except Exception as exc:
            failed += 1
            print(f"{sym}: 5-minute bars not saved ({exc})")
        try:
            d1 = _fetch(y, "1d", "5y")
            if len(d1):
                d1.to_pickle(base / "1d" / f"{sym}.pkl")
                saved1 += 1
        except Exception:
            pass
        time.sleep(0.25)
    print(f"Saved {saved5} files of 5-minute bars and {saved1} files of daily bars in {base}")
    if failed:
        print(f"{failed} symbols failed (no internet, or Yahoo had no data). Try again later.")
    print("Open the Live screen and press Replay a past session to see the new dates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
