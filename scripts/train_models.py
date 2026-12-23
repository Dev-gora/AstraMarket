"""Train and evaluate stock and crypto models on stored history (chronological split).

Usage:
    python scripts/train_models.py [--markets IN_STOCK,CRYPTO] [--horizons 1,5,20] [--algorithm auto|logistic]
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
from app.services import model_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Train Financer forecasting models.")
    parser.add_argument("--markets", default="IN_STOCK,CRYPTO")
    parser.add_argument("--horizons", default="1,5,20")
    parser.add_argument("--algorithm", default="auto", choices=["auto", "logistic", "xgboost"])
    args = parser.parse_args()
    markets = tuple(m.strip().upper() for m in args.markets.split(",") if m.strip())
    horizons = tuple(int(h) for h in args.horizons.split(",") if h.strip())
    db = Database(default_data_dir() / "financer.db")
    try:
        result = model_service.train_all(db, load_settings(), markets=markets, horizons=horizons, algorithm=args.algorithm)
        print(f"Training finished at {result['trained_at']}.")
        for run in result["runs"]:
            promo = "PROMOTED" if run["promotion"].get("promote") else "not promoted"
            line = f"{run['model_key']}: {run['status']} ({run.get('algorithm') or '-'}) -> {promo}"
            m = run.get("metrics")
            if m:
                line += f" | test acc {m['test_accuracy']} brier {m['test_brier']} calib err {m['calibration_error']} net {m['net_return_pct']}% trades {m['trades']}"
            print(line)
            if run["status"] != "OK":
                print("  " + "; ".join(run["promotion"].get("reasons") or []))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
