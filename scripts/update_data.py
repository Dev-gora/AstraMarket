"""Download real daily market data into the local Financer database.

Sources: NSE NIFTY 50 list, Yahoo Finance daily adjusted bars (stocks, ETFs, index, crypto),
Google News RSS (optional headlines).

Usage:
    python scripts/update_data.py [--years 10] [--limit N] [--no-crypto] [--no-etfs] [--news]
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
from app.services import market_data_service, news_service, picks_service, scan_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Update Financer market data from public sources.")
    parser.add_argument("--years", type=float, default=10.0, help="Years of history for new instruments")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of instruments updated")
    parser.add_argument("--no-crypto", action="store_true", help="Skip BTC and ETH")
    parser.add_argument("--no-etfs", action="store_true", help="Skip ETFs")
    parser.add_argument("--no-stocks", action="store_true", help="Skip NIFTY 50 stocks")
    parser.add_argument("--news", action="store_true", help="Also refresh headlines for stored instruments")
    parser.add_argument("--no-picks", action="store_true", help="Skip the AI Stock Picks refresh after the data update")
    args = parser.parse_args()

    settings = load_settings()
    data_dir = default_data_dir()
    db = Database(data_dir / "financer.db")
    try:
        def progress(info: dict) -> None:
            print(f"[{info['done']}/{info['total']}] {info['last']}", flush=True)

        result = market_data_service.update_market_data(
            db,
            settings,
            years=args.years,
            include_stocks=not args.no_stocks,
            include_crypto=not args.no_crypto,
            include_etfs=not args.no_etfs,
            limit=args.limit,
            progress=progress,
        )
        print(f"Data update: {result['status']}. Instruments updated: {result['updated']}/{result['instruments']}. New candles: {result['candles_inserted']}. Corporate actions: {result['corporate_actions_added']}.")
        for note in result["notes"]:
            print("Note: " + note)
        for err in result["errors"][:20]:
            print(f"Error: {err['symbol']}: {err['error']}")
        if args.news:
            done = 0
            for inst in scan_service.load_instruments(db):
                if (inst.metadata or {}).get("demo"):
                    continue
                res = news_service.refresh_news(db, inst)
                done += 1
                if res.get("error"):
                    print(f"News error {inst.symbol}: {res['error']}")
            print(f"News refreshed for {done} instruments.")
        if not args.no_picks and result["status"] in ("DONE", "PARTIAL") and args.limit is None:
            print("Refreshing AI Stock Picks (runs the shared scanner and stores a new pick run)...", flush=True)
            pr = picks_service.refresh_picks(db, settings)
            c = pr["counts"]
            print(
                f"Picks: BUY {c['buys']}, WATCH {c['watches']}, AVOID {c['avoids']}, holdings attention {c['holdings_attention']}, "
                f"best {c['best']}. New {c['new_picks']}, kept {c['kept_picks']}, superseded {c['superseded']}, closed {c['closed']}."
            )
        return 0 if result["status"] in ("DONE", "PARTIAL") else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
