"""Refresh headlines and keyword sentiment for stored instruments.

Usage:
    python scripts/refresh_news.py [--limit N] [--instrument SYMBOL]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.database import Database  # noqa: E402
from app.config import default_data_dir  # noqa: E402
from app.services import news_service, scan_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh news headlines for stored instruments.")
    parser.add_argument("--limit", type=int, default=None, help="Only first N instruments")
    parser.add_argument("--instrument", default=None, help="Only this symbol")
    args = parser.parse_args()
    db = Database(default_data_dir() / "financer.db")
    try:
        instruments = [i for i in scan_service.load_instruments(db) if not (i.metadata or {}).get("demo")]
        if args.instrument:
            instruments = [i for i in instruments if i.symbol.upper() == args.instrument.upper()]
        if args.limit:
            instruments = instruments[: args.limit]
        total_new = 0
        errors = 0
        for inst in instruments:
            res = news_service.refresh_news(db, inst)
            total_new += res.get("inserted", 0)
            if res.get("error"):
                errors += 1
                print(f"Error {inst.symbol}: {res['error']}")
        print(f"News refreshed for {len(instruments)} instruments. New items: {total_new}. Errors: {errors}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
