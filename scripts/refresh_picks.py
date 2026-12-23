"""Refresh AI Stock Picks: evaluate open picks, run the scanner and store a new pick run.

Every recommendation is stored permanently. Old pick rows are never changed or deleted;
material changes create a new pick row and append history events.

Usage:
    python scripts/refresh_picks.py [--evaluate-only]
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
from app.services import picks_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the AstraMarket AI Stock Picks engine.")
    parser.add_argument("--evaluate-only", action="store_true", help="Only track open picks against stored bars; do not scan")
    parser.add_argument("--no-scan", action="store_true", help="Build picks from fresh analysis without saving a new scan run")
    args = parser.parse_args()

    settings = load_settings()
    db = Database(default_data_dir() / "financer.db")
    try:
        if args.evaluate_only:
            result = picks_service.evaluate_open_picks(db)
            print(f"Picks evaluated: {result['evaluated']}. Outcome rows written: {result['updated']}. Newly decided: {result['decided']}.")
            return 0
        result = picks_service.refresh_picks(db, settings, run_scan_first=not args.no_scan)
        counts = result["counts"]
        print(
            f"Picks refresh {result['status']}: run {result['run_id']}. Data as of {result['data_as_of']}. "
            f"Analysed {result['analysed']}/{result['universe']} stocks. Regime {result['market_regime']}."
        )
        print(
            f"Proposed {counts['proposed']}: BUY {counts['buys']}, WATCH {counts['watches']}, AVOID {counts['avoids']}, "
            f"holdings attention {counts['holdings_attention']}, best list {counts['best']}."
        )
        print(f"New records: {counts['new_picks']}, unchanged kept: {counts['kept_picks']}, superseded: {counts['superseded']}, closed: {counts['closed']}.")
        print(f"By strategy: {counts['by_strategy']}")
        ev = result.get("evaluation") or {}
        print(f"Open picks evaluated before the scan: {ev.get('evaluated', 0)}; outcome rows written: {ev.get('updated', 0)}; newly decided: {ev.get('decided', 0)}.")
        print("Note: " + result["note"])
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
