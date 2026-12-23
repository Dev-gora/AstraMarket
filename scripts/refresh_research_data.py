"""Refresh research data: fundamentals, AMFI mutual fund NAVs and NSE IPO list.

Usage:
    python scripts/refresh_research_data.py [--fundamentals] [--funds] [--ipos] [--limit N] [--force]
With no flags all three are refreshed. Fundamentals are loaded for stored Indian stocks that
do not have them yet, unless --force is given.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.database import Database  # noqa: E402
from app.config import default_data_dir, load_settings  # noqa: E402
from app.services import fundamentals_service, ipo_service, mutual_fund_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh fundamentals, mutual fund NAVs and IPO list.")
    parser.add_argument("--fundamentals", action="store_true", help="Load company fundamentals for stored stocks")
    parser.add_argument("--funds", action="store_true", help="Download the AMFI NAVAll mutual fund snapshot")
    parser.add_argument("--ipos", action="store_true", help="Download the NSE upcoming/current IPO list")
    parser.add_argument("--limit", type=int, default=None, help="Limit the number of stocks for fundamentals")
    parser.add_argument("--force", action="store_true", help="Reload fundamentals that are already stored")
    args = parser.parse_args()
    load_settings()
    do_all = not (args.fundamentals or args.funds or args.ipos)
    db = Database(default_data_dir() / "financer.db")
    try:
        if args.funds or do_all:
            res = mutual_fund_service.refresh_mutual_funds(db)
            print(f"Mutual funds: {res['status']}, {res['schemes']} open-ended schemes, NAV date {res.get('nav_date')}.")
        if args.ipos or do_all:
            res = ipo_service.refresh_ipos(db)
            print(f"IPOs: {res['status']}, {res['issues']} current/upcoming issues.")
        if args.fundamentals or do_all:
            def progress(info: dict) -> None:
                if info["done"] % 25 == 0 or info["done"] == info["total"]:
                    print(f"[{info['done']}/{info['total']}] {info['last']} (errors {info['errors']})", flush=True)

            res = fundamentals_service.refresh_all(db, limit=args.limit, force=args.force, progress=progress)
            print(f"Fundamentals: {res['status']}, loaded {res['loaded']} of {res['targets']} target stocks, skipped {res['skipped']}, errors {res['error_count']}.")
            for err in res["errors"][:10]:
                print(f"  Error: {err['symbol']}: {err['error']}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
