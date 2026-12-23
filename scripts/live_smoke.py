"""Opt-in live smoke check for the public data sources.

This script is NOT part of the test suite. It makes a few real HTTPS requests to
official/limited public sources, parses the response with the project's parsers,
and prints what it saw. It writes nothing into the app database.

Usage:
    python scripts/live_smoke.py [YYYY-MM-DD]
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.data import coindcx, nse  # noqa: E402
from app.adapters.data.http_client import GuardedHttpClient, SourceHttpError  # noqa: E402

NSE_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


def try_nse(client: GuardedHttpClient, day: date) -> None:
    stamp = day.strftime("%Y%m%d")
    url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{stamp}_F_0000.csv.zip"
    try:
        resp = client.get(url, headers=NSE_HEADERS)
        import io
        import zipfile

        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            text = zf.read(names[0]).decode("utf-8", errors="replace")
        parsed = nse.parse_udiff_bhavcopy(text)
        print(f"NSE UDiFF {day.isoformat()}: HTTP {resp.status_code}, rows={len(parsed['rows'])}, quarantined={len(parsed['quarantined'])}, first={parsed['rows'][0]['symbol'] if parsed['rows'] else None}")
    except SourceHttpError as exc:
        print(f"NSE UDiFF {day.isoformat()}: {exc.code} ({exc.status})")
    except Exception as exc:  # report, never hide
        print(f"NSE UDiFF {day.isoformat()}: parse or fetch problem: {type(exc).__name__}: {exc}")


def try_nse_master(client: GuardedHttpClient) -> None:
    try:
        resp = client.get("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", headers=NSE_HEADERS)
        insts = nse.parse_equity_master(resp.text)
        print(f"NSE equity master: HTTP {resp.status_code}, instruments={len(insts)}, first={insts[0].symbol if insts else None}")
    except Exception as exc:
        print(f"NSE equity master: {type(exc).__name__}: {exc}")


def try_coindcx(client: GuardedHttpClient) -> None:
    try:
        r = client.get("https://api.coindcx.com/exchange/v1/markets_details")
        pairs = coindcx.parse_markets_details(r.json())
        filtered = coindcx.filter_usdt_pairs(pairs, max_pairs=20)
        print(f"CoinDCX markets_details: HTTP {r.status_code}, pairs={len(pairs)}, usdt_kept={len(filtered['kept'])}, first={filtered['kept'][0]['pair_code'] if filtered['kept'] else None}")
        now = int(datetime.now(timezone.utc).timestamp())
        # The live endpoint requires "interval" ("resolution" alone returns HTTP 422).
        c = client.get(
            "https://public.coindcx.com/market_data/candles",
            params={"pair": "B-BTC_USDT", "from": now - 5 * 86400, "to": now, "interval": "1d", "limit": 10},
        )
        candles = coindcx.parse_candles(c.json())
        print(f"CoinDCX candles BTC_USDT: HTTP {c.status_code}, candles={len(candles)}, ascending={candles[0].open_time < candles[-1].open_time if len(candles) > 1 else None}")
    except Exception as exc:
        print(f"CoinDCX: {type(exc).__name__}: {exc}")


def main() -> int:
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else (date.today() - timedelta(days=1))
    client = GuardedHttpClient(
        allowed_hosts={"nsearchives.nseindia.com", "api.coindcx.com", "public.coindcx.com"},
        timeout=20.0,
        max_retries=1,
    )
    try:
        try_nse(client, day)
        if day.weekday() >= 5:
            print("Note: chosen date is a weekend, so NSE files may be absent.")
        try_nse_master(client)
        try_coindcx(client)
    finally:
        client.close()
    print("Live smoke check done. External terms and availability can change; results are informational.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
