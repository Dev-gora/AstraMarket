"""Run a historical replay with saved predictions and scored outcomes.

Usage:
    python scripts/replay.py [--start 2023-01-03] [--end YYYY-MM-DD] [--step 5] [--horizons 5] [--markets IN_STOCK,CRYPTO]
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
from app.services import replay_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Financer historical replay.")
    parser.add_argument("--start", default=replay_service.DEFAULT_START)
    parser.add_argument("--end", default=None)
    parser.add_argument("--step", type=int, default=5)
    parser.add_argument("--markets", default="IN_STOCK,CRYPTO")
    parser.add_argument("--horizons", default="5")
    parser.add_argument("--limit-instruments", type=int, default=None)
    args = parser.parse_args()
    db = Database(default_data_dir() / "financer.db")
    try:
        result = replay_service.run_replay(
            db,
            load_settings(),
            start_date=args.start,
            end_date=args.end,
            step_bars=args.step,
            markets=tuple(m.strip().upper() for m in args.markets.split(",") if m.strip()),
            horizons=tuple(int(h) for h in args.horizons.split(",") if h.strip()),
            limit_instruments=args.limit_instruments,
        )
        s = result["summary"]
        print(f"Replay {result['run_id']}: {result['status']}. Rows {s['rows']}, hit rate {s['hit_rate_pct']}%, direction accuracy {s['direction_accuracy_pct']}%.")
        print(f"Avg net return {s['avg_net_return_pct']}%, median {s['median_net_return_pct']}%, positive-net signals {s['positive_net_rate_pct']}%.")
        for err in s["errors"]:
            print("Note: " + err)
        return 0 if result["status"] in ("DONE", "PARTIAL") else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
