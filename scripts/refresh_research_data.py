"""Refresh research data: reported company fundamentals for stored Indian stocks.

Usage:
    python scripts/refresh_research_data.py [--limit N] [--force]
Fundamentals are loaded for stored Indian stocks that do not have them yet,
unless --force is given.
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
from app.services import fundamentals_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh company fundamentals for stored stocks.")
    parser.add_argument("--limit", type=int, default=None, help="Limit the number of stocks for fundamentals")
    parser.add_argument("--force", action="store_true", help="Reload fundamentals that are already stored")
    args = parser.parse_args()
    load_settings()
    db = Database(default_data_dir() / "financer.db")
    try:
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
