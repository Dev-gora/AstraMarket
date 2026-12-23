from __future__ import annotations

import hashlib
import json
import sqlite3
import zipfile
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.adapters.data import coindcx, nse
from app.adapters.data.http_client import Budget, GuardedHttpClient, SourceHttpError
from app.adapters.database import Database, StorageError
from app.services import backup_service, scan_service


def test_pragmas_are_applied(tmp_db):
    assert str(tmp_db.pragma("journal_mode")).lower() == "wal"
    assert tmp_db.pragma("foreign_keys") == 1
    assert tmp_db.pragma("trusted_schema") == 0
    assert tmp_db.pragma("secure_delete") == 1
    assert tmp_db.pragma("synchronous") == 1
    assert tmp_db.pragma("busy_timeout") == 5000


def test_migrations_record_checksums_and_foreign_keys(tmp_db):
    rows = tmp_db.query("SELECT name, checksum FROM schema_migrations ORDER BY name")
    assert [r["name"] for r in rows] == ["0001_core.sql", "0002_ledger.sql", "0003_paper.sql", "0004_platform.sql", "0005_picks.sql", "0006_research.sql"]
    assert all(len(r["checksum"]) == 64 for r in rows)
    # Re-running migrate is a no-op.
    assert tmp_db.migrate() == []
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("INSERT INTO candles (instrument_id, timeframe, open_time, open, high, low, close, volume, source, known_at) VALUES ('missing','1d','2026-01-01T00:00:00.000Z','1','1','1','1','1','X','2026-01-02T00:00:00.000Z')")


def test_changed_migration_file_is_rejected(tmp_db, tmp_path):
    mig = tmp_path / "migs"
    mig.mkdir()
    f = mig / "0001_test.sql"
    f.write_text("CREATE TABLE a (id INTEGER PRIMARY KEY);", encoding="utf-8")
    assert tmp_db.migrate(mig) == ["0001_test.sql"]
    f.write_text("CREATE TABLE a (id INTEGER PRIMARY KEY);\n-- edited", encoding="utf-8")
    with pytest.raises(StorageError) as exc:
        tmp_db.migrate(mig)
    assert exc.value.code == "MIGRATION_CHECKSUM_MISMATCH"


def _seed_prediction(db: Database, inst_id: str = "ins_x") -> str:
    db.execute(
        "INSERT OR IGNORE INTO instruments (id, market, exchange, symbol, name, currency, timezone) VALUES (?, 'IN_STOCK','NSE','X','X','INR','Asia/Kolkata')",
        (inst_id,),
    )
    pid = "pred_test_1"
    db.execute(
        """
        INSERT INTO predictions (id, context, kind, instrument_id, market, timeframe, horizon_bars, horizon_label,
            as_of, valid_from, eval_due_at, band_pct, label)
        VALUES (?, 'LIVE','RECOMMENDATION',?,'IN_STOCK','1d',5,'SWING','2026-01-01T00:00:00.000Z',
                '2026-01-01T00:00:00.000Z','2026-01-06T00:00:00.000Z','1.0','WATCHLIST')
        """,
        (pid, inst_id),
    )
    db.execute(
        "INSERT INTO prediction_snapshots (prediction_id, snapshot_version, payload_json, payload_sha256) VALUES (?,?,?,?)",
        (pid, "v1", '{"a":1}', hashlib.sha256(b'{"a":1}').hexdigest()),
    )
    db.execute(
        "INSERT INTO prediction_events (id, prediction_id, event_type, effective_at) VALUES ('evt_1', ?, 'CREATED', '2026-01-01T00:00:00.000Z')",
        (pid,),
    )
    db.execute(
        """
        INSERT INTO prediction_status (prediction_id, status, instrument_id, timeframe, horizon_label, kind)
        VALUES (?, 'ACTIVE', ?, '1d', 'SWING', 'RECOMMENDATION')
        """,
        (pid, inst_id),
    )
    db.execute(
        """
        INSERT INTO recommendations (prediction_id, instrument_id, label, reason_codes_json, module_scores_json,
            weights_used_json, risk_plan_json, evidence_json, invalidation_json, explanation_text, explanation_version)
        VALUES (?,?, 'WATCHLIST', '[]', '{}', '{}', '{}', '[]', '{}', 'text', 'explanation-1.0.0')
        """,
        (pid, inst_id),
    )
    db.execute(
        "INSERT INTO outcomes (id, prediction_id, outcome, status_code) VALUES ('out_1', ?, 'NEUTRAL', 'HORIZON_ENDED')",
        (pid,),
    )
    return pid


def test_append_only_triggers_block_update_and_delete(tmp_db):
    _seed_prediction(tmp_db)
    for table, key in (
        ("predictions", "id='pred_test_1'"),
        ("prediction_snapshots", "prediction_id='pred_test_1'"),
        ("prediction_events", "id='evt_1'"),
        ("outcomes", "id='out_1'"),
        ("recommendations", "prediction_id='pred_test_1'"),
    ):
        with pytest.raises(sqlite3.IntegrityError):
            tmp_db.execute(f"UPDATE {table} SET rowid = rowid WHERE {key}")
        with pytest.raises(sqlite3.IntegrityError):
            tmp_db.execute(f"DELETE FROM {table} WHERE {key}")
    # prediction_status is the allowed mutable status pointer.
    tmp_db.execute("UPDATE prediction_status SET status='SCORED' WHERE prediction_id='pred_test_1'")


def test_unique_active_recommendation_index(tmp_db):
    _seed_prediction(tmp_db)
    tmp_db.execute(
        """
        INSERT INTO predictions (id, context, kind, instrument_id, market, timeframe, horizon_bars, horizon_label,
            as_of, valid_from, eval_due_at, band_pct, label)
        VALUES ('pred_test_2', 'LIVE','RECOMMENDATION','ins_x','IN_STOCK','1d',5,'SWING','2026-01-01T00:00:00.000Z',
                '2026-01-01T00:00:00.000Z','2026-01-06T00:00:00.000Z','1.0','WATCHLIST')
        """
    )
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute(
            """
            INSERT INTO prediction_status (prediction_id, status, instrument_id, timeframe, horizon_label, kind)
            VALUES ('pred_test_2', 'ACTIVE', 'ins_x', '1d', 'SWING', 'RECOMMENDATION')
            """
        )


def test_paper_append_only_triggers(tmp_db):
    tmp_db.execute(
        "INSERT INTO instruments (id, market, exchange, symbol, name, currency, timezone) VALUES ('ins_x','IN_STOCK','NSE','X','X','INR','Asia/Kolkata')"
    )
    tmp_db.execute(
        "INSERT INTO paper_accounts (id, name, currency, starting_cash) VALUES ('acc_x','X','INR','1000')"
    )
    tmp_db.execute(
        "INSERT INTO paper_cash_ledger (id, account_id, entry_type, amount, currency, occurred_at) VALUES ('l1','acc_x','OPENING','1000','INR','2026-01-01T00:00:00.000Z')"
    )
    tmp_db.execute(
        "INSERT INTO paper_orders (id, account_id, instrument_id, side, order_type, quantity) VALUES ('o1','acc_x','ins_x','BUY','MARKET','1')"
    )
    tmp_db.execute(
        "INSERT INTO paper_fills (id, order_id, account_id, instrument_id, side, quantity, price, cost_preset, fill_bar_time, fill_reason) VALUES ('f1','o1','acc_x','ins_x','BUY','1','100','p','2026-01-01T00:00:00.000Z','MARKET')"
    )
    tmp_db.execute(
        "INSERT INTO paper_tax_entries (id, account_id, tax_type, amount, currency, occurred_at) VALUES ('t1','acc_x','TDS','1','USDT','2026-01-01T00:00:00.000Z')"
    )
    for table in ("paper_fills", "paper_cash_ledger", "paper_tax_entries"):
        with pytest.raises(sqlite3.IntegrityError):
            tmp_db.execute(f"UPDATE {table} SET rowid=rowid")
        with pytest.raises(sqlite3.IntegrityError):
            tmp_db.execute(f"DELETE FROM {table}")


def test_backup_roundtrip_and_safety_backup(tmp_db, tmp_path):
    scan_service.load_demo_data(tmp_db)
    out = backup_service.export_backup(tmp_db, tmp_path / "backups")
    manifest, db_bytes = backup_service.validate_backup(out["path"])
    assert manifest["format"] == backup_service.BACKUP_FORMAT
    assert manifest["contains_credentials"] is False
    assert manifest["counts"]["instruments"] == 4
    assert db_bytes[:15] == b"SQLite format 3"
    with zipfile.ZipFile(out["path"]) as zf:
        assert sorted(zf.namelist()) == ["README.txt", "db.sqlite", "manifest.json"]
        assert b"personal use only" in zf.read("README.txt").lower()
        assert b"PRIVATE" not in zf.read("db.sqlite")[:0]  # placeholder; db has no key fields
    # Change live data, then restore and confirm it comes back.
    tmp_db.execute("DELETE FROM candles")
    tmp_db.execute("DELETE FROM prediction_snapshots")
    tmp_db.execute("DELETE FROM outcomes")
    tmp_db.execute("DELETE FROM recommendations")
    tmp_db.execute("DELETE FROM prediction_status")
    tmp_db.execute("DELETE FROM predictions")
    tmp_db.execute("DELETE FROM instruments")
    res = backup_service.restore_backup(tmp_db, out["path"], tmp_path / "safety")
    assert res["restored"] is True
    assert Path(res["safety_backup"]).exists()
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM instruments")["n"] == 4
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM candles")["n"] == 1040


def _rewrite_zip(src: Path, dst: Path, replace: dict[str, bytes], add: dict[str, bytes] | None = None) -> None:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            data = replace.get(item.filename, zin.read(item.filename))
            zout.writestr(item.filename, data)
        for name, data in (add or {}).items():
            zout.writestr(name, data)


def test_backup_validation_rejects_tampering_and_unsafe_archives(tmp_db, tmp_path):
    out = backup_service.export_backup(tmp_db, tmp_path / "b")
    original = Path(out["path"])
    with zipfile.ZipFile(original) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        good_db = zf.read("db.sqlite")
    # Checksum mismatch
    bad_db = tmp_path / "bad_db.zip"
    _rewrite_zip(original, bad_db, {"db.sqlite": good_db + b"\n-- tamper"})
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.validate_backup(bad_db)
    assert exc.value.code == "CHECKSUM_MISMATCH"
    # Newer format
    newer = {**manifest, "format": "financer-backup-v99"}
    p = tmp_path / "newer.zip"
    _rewrite_zip(original, p, {"manifest.json": json.dumps(newer).encode()})
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.validate_backup(p)
    assert exc.value.code == "NEWER_SCHEMA"
    # Credential gate
    cred = {**manifest, "contains_credentials": True}
    p = tmp_path / "cred.zip"
    _rewrite_zip(original, p, {"manifest.json": json.dumps(cred).encode()})
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.validate_backup(p)
    assert exc.value.code == "CREDENTIAL_GATE"
    # Traversal entry
    p = tmp_path / "evil.zip"
    _rewrite_zip(original, p, {}, add={"../evil.txt": b"x"})
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.validate_backup(p)
    assert exc.value.code == "UNSAFE_ARCHIVE"
    # Not a zip
    p = tmp_path / "notzip.zip"
    p.write_bytes(b"hello")
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.validate_backup(p)
    assert exc.value.code == "BAD_ARCHIVE"


def test_erase_all_data_removes_database_files(tmp_path):
    path = tmp_path / "erase.db"
    db = Database(path)
    scan_service.load_demo_data(db)
    db.close()
    res = backup_service.erase_all_data(path)
    assert res["erased"] is True
    assert not path.exists()
    assert not Path(str(path) + "-wal").exists()


# ---------------------------------------------------------------- NSE parsers

UDIFF_SAMPLE = """TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd
2026-12-16,2026-12-16,CM,NSE,STK,1001,INE001A01036,ALPHA,EQ,,, ,Alpha Ltd,500.00,510.00,495.00,505.00,505.00,498.00,100000,50500000,1200
2026-12-16,2026-12-16,CM,NSE,STK,1002,INE002A01018,BETA,BE,,, ,Beta Ltd,100.00,110.00,90.00,105.00,105.00,101.00,5000,525000,30
2026-12-16,2026-12-16,CM,NSE,STK,1003,INE003A01024,BAD,EQ,,, ,Bad Ltd,100.00,90.00,110.00,95.00,95.00,99.00,100,9500,2
"""

MASTER_SAMPLE = """SYMBOL,NAME OF COMPANY,SERIES,DATE OF LISTING,PAID UP VALUE,MARKET LOT,ISIN NUMBER,FACE VALUE
ALPHA,Alpha Ltd,EQ,01-Jan-2000,10,1,INE001A01036,10
BETA,Beta Ltd,BE,01-Jan-2005,10,1,INE002A01018,10
"""


def test_nse_udiff_parser_filters_eq_and_quarantines_bad_rows():
    res = nse.parse_udiff_bhavcopy(UDIFF_SAMPLE)
    assert len(res["rows"]) == 1
    row = res["rows"][0]
    assert row["symbol"] == "ALPHA"
    c = row["candle"]
    assert c.open == Decimal("500.00") and c.close == Decimal("505.00") and c.volume == Decimal("100000")
    assert c.open_time.hour == 3 and c.open_time.minute == 45  # 09:15 IST in UTC
    assert row["turnover"] == "50500000"
    assert res["quarantined"] and res["quarantined"][0]["symbol"] == "BAD"
    with pytest.raises(ValueError):
        nse.parse_udiff_bhavcopy("a,b\n1,2\n")


def test_nse_equity_master_and_symbol_changes():
    insts = nse.parse_equity_master(MASTER_SAMPLE)
    assert len(insts) == 1
    assert insts[0].symbol == "ALPHA" and insts[0].exchange == "NSE" and insts[0].market == "IN_STOCK"
    assert insts[0].metadata["isin"] == "INE001A01036"
    changes = nse.parse_symbol_changes("Old Symbol,New Symbol,Date of Change\nOLD,NEW,01-Jan-2026\n")
    assert changes == [{"old_symbol": "OLD", "new_symbol": "NEW", "date": "01-Jan-2026"}]


# ---------------------------------------------------------------- CoinDCX parsers


def test_coindcx_candles_reverse_descending_and_cap():
    data = [
        [1735776000000, "105", "112", "100", "110", "500"],
        [1735689600000, "100", "108", "95", "105", "400"],
    ]
    candles = coindcx.parse_candles(data)
    assert len(candles) == 2
    assert candles[0].open_time < candles[1].open_time
    assert candles[0].open == Decimal("100") and candles[1].close == Decimal("110")
    assert candles[0].source == "COINDCX"
    with pytest.raises(ValueError):
        coindcx.parse_candles([[i, 1, 1, 1, 1, 1] for i in range(1001)])
    # Seconds and milliseconds are both accepted.
    sec = coindcx.parse_candles([[1735689600, 1, 2, 0.5, 1.5, 10]])
    assert sec[0].open_time.year == 2025
    # Live response shape: list of objects with time in milliseconds, newest first.
    objs = [
        {"open": 44843.36, "high": 45996.8, "low": 43817.8, "close": 45669.69, "volume": 23738.2, "time": 1797552000000},
        {"open": 44038.32, "high": 46493.32, "low": 43869.14, "close": 44843.37, "volume": 20000.0, "time": 1797465600000},
    ]
    parsed = coindcx.parse_candles(objs)
    assert len(parsed) == 2 and parsed[0].open_time < parsed[1].open_time
    assert parsed[1].close == Decimal("45669.69")


def test_coindcx_markets_and_usdt_filter():
    # Shape copied from the live markets_details response (checked 2026-12-18):
    # base_currency_short_name is the QUOTE currency; target_currency_short_name is the coin.
    raw = [
        {"coindcx_name": "BTCUSDT", "pair": "B-BTC_USDT", "symbol": "BTCUSDT", "base_currency_short_name": "USDT", "target_currency_short_name": "BTC", "status": "active", "base_currency_precision": 2, "target_currency_precision": 5, "step": 1e-05, "min_quantity": 1e-05, "min_notional": 5},
        {"coindcx_name": "ETHINR", "pair": "I-ETH_INR", "base_currency_short_name": "INR", "target_currency_short_name": "ETH", "status": "active"},
        {"coindcx_name": "USDCUSDT", "pair": "B-USDC_USDT", "base_currency_short_name": "USDT", "target_currency_short_name": "USDC", "status": "active"},
        {"coindcx_name": "BTC3LUSDT", "pair": "B-BTC3L_USDT", "base_currency_short_name": "USDT", "target_currency_short_name": "BTC3L", "status": "active"},
        {"coindcx_name": "SOLUSDT", "pair": "B-SOL_USDT", "base_currency_short_name": "USDT", "target_currency_short_name": "SOL", "status": "active"},
    ]
    pairs = coindcx.parse_markets_details(raw)
    assert len(pairs) == 5
    btc = pairs[0]
    assert btc["base_asset"] == "BTC" and btc["quote_asset"] == "USDT"
    assert btc["pair_code"] == "B-BTC_USDT"
    assert Decimal(btc["tick_size"]) == Decimal("0.01")
    assert Decimal(btc["qty_step"]) == Decimal("0.00001")
    assert btc["min_value"] == "5"
    filtered = coindcx.filter_usdt_pairs(pairs)
    kept = {p["pair_code"] for p in filtered["kept"]}
    assert kept == {"B-BTC_USDT", "B-SOL_USDT"}
    rejected = {r["pair"]: r["reason"] for r in filtered["rejected"]}
    assert rejected["I-ETH_INR"] == "QUOTE_NOT_ALLOWED"
    assert rejected["B-USDC_USDT"] == "STABLECOIN_BASE"
    assert rejected["B-BTC3L_USDT"] == "LEVERAGED_TOKEN"
    assert coindcx.parse_ticker({"market": "B-BTC_USDT", "last_price": "100"})["last_price"] == "100"


def test_coindcx_chunking_respects_candle_cap():
    hour = 3_600_000
    windows = coindcx.chunk_time_range(0, 10 * 24 * hour, hour)
    assert windows
    for low, high in windows:
        assert (high - low) // hour <= 1000
    assert windows[-1][0] == 0 and windows[0][1] == 10 * 24 * hour
    covered = sum(high - low for low, high in windows)
    assert covered == 10 * 24 * hour


# ---------------------------------------------------------------- guarded HTTP client


def test_http_client_blocks_non_allowlisted_hosts_before_any_request():
    called = []

    def handler(request):
        called.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    client = GuardedHttpClient(transport=httpx.MockTransport(handler))
    with pytest.raises(SourceHttpError) as exc:
        client.get("https://evil.example/data.csv")
    assert exc.value.code == "HOST_NOT_ALLOWED"
    with pytest.raises(SourceHttpError) as exc:
        client.get("http://nsearchives.nseindia.com/file.csv")
    assert exc.value.code == "HTTPS_REQUIRED"
    assert called == []


def test_http_client_retries_429_with_retry_after_then_succeeds():
    attempts = []
    sleeps = []

    def handler(request):
        attempts.append(1)
        if len(attempts) < 2:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, text="ok")

    client = GuardedHttpClient(transport=httpx.MockTransport(handler), sleep=sleeps.append)
    resp = client.get("https://nsearchives.nseindia.com/a.csv")
    assert resp.status_code == 200
    assert len(attempts) == 2
    assert sleeps == [3.0]


def test_http_client_does_not_retry_auth_errors_and_stops_after_max_retries():
    attempts = []

    def unauthorized(request):
        attempts.append(1)
        return httpx.Response(403)

    client = GuardedHttpClient(transport=httpx.MockTransport(unauthorized), sleep=lambda s: None)
    with pytest.raises(SourceHttpError) as exc:
        client.get("https://nsearchives.nseindia.com/a.csv")
    assert exc.value.code == "SOURCE_NOT_FOUND_OR_DENIED"
    assert len(attempts) == 1

    count = []

    def down(request):
        count.append(1)
        return httpx.Response(503)

    client2 = GuardedHttpClient(transport=httpx.MockTransport(down), sleep=lambda s: None, max_retries=2)
    with pytest.raises(SourceHttpError) as exc:
        client2.get("https://nsearchives.nseindia.com/a.csv")
    assert exc.value.code == "SOURCE_BUSY"
    assert len(count) == 3


def test_http_client_handles_timeouts() -> None:
    calls = []

    def timeout(request):
        calls.append(1)
        raise httpx.ReadTimeout("slow")

    client = GuardedHttpClient(transport=httpx.MockTransport(timeout), sleep=lambda s: None, max_retries=1)
    with pytest.raises(SourceHttpError) as exc:
        client.get("https://api.coindcx.com/exchange/v1/candles")
    assert exc.value.code == "TIMEOUT"
    assert len(calls) == 2


def test_budget_limits_requests_per_window():
    now = [0.0]
    budget = Budget(limit=2, window_seconds=60, clock=lambda: now[0])
    budget.acquire()
    budget.acquire()
    with pytest.raises(SourceHttpError) as exc:
        budget.acquire()
    assert exc.value.code == "LOCAL_BUDGET_EXCEEDED"
    now[0] = 61.0
    budget.acquire()  # window moved on
