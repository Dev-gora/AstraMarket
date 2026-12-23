from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.database import Database
from app.config import load_settings
from app.core.models import iso
from app.core.paper import PaperError
from app.main import create_app
from app.services import paper_service, scan_service

TOKEN = "test-launch-token-123"


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=tmp_path / "api.db", token=TOKEN, settings=load_settings())
    with TestClient(app) as c:
        c.headers.update({"X-App-Token": TOKEN})
        yield c
    app.state.db.close()


def test_api_security_headers_token_and_host_checks(client):
    # Static shell needs no token.
    r = client.get("/")
    assert r.status_code == 200
    assert "Financer" in r.text
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers.keys()}

    assert client.get("/api/health").status_code == 200
    # Token is required for data endpoints.
    r = client.get("/api/status", headers={"X-App-Token": ""})
    assert r.status_code == 401
    err = r.json()["error"]
    assert err["code"] == "AUTH_REQUIRED"
    r = client.get("/api/status", headers={"X-App-Token": "wrong"})
    assert r.status_code == 401
    r = client.get("/api/status", params={"token": TOKEN}, headers={"X-App-Token": ""})
    assert r.status_code == 200
    # Foreign Host header is rejected.
    r = client.get("/api/health", headers={"host": "evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "HOST_NOT_ALLOWED"
    # Foreign Origin is rejected.
    r = client.get("/api/health", headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"
    # Local origin is allowed.
    r = client.get("/api/health", headers={"origin": "http://127.0.0.1:8810"})
    assert r.status_code == 200
    # Non-JSON POST is rejected.
    r = client.post("/api/scan", content=b"x=1", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


def test_demo_scan_and_determinism_through_api(client):
    r = client.post("/api/scan", json={})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "NO_DATA"

    r = client.post("/api/demo/load", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "DEMO_SYNTHETIC"
    assert "not real market data" in body["disclaimer"].lower()

    s = client.get("/api/status").json()
    assert s["instruments"] == 4 and s["candles"] == 1040
    assert s["demo_data_present"] is True
    assert s["paper_only"] is True
    assert s["validation"]["probability_available"] is False

    r1 = client.post("/api/scan", json={}).json()
    assert r1["status"] == "DONE" and r1["analysed"] == 4
    assert all(label in ("BUY", "BUY MORE", "HOLD", "PARTIAL SELL", "SELL", "WATCHLIST", "IGNORE", "NO TRADE", "DATA_STALE", "INSUFFICIENT_DATA", "DATA_UNAVAILABLE") for label in r1["labels"])
    r2 = client.post("/api/scan", json={}).json()
    # Same data and rules -> same decisions.
    for a, b in zip(sorted(r1["results"], key=lambda x: x["instrument_id"]), sorted(r2["results"], key=lambda x: x["instrument_id"])):
        assert (a["label"], a["score"], a["confidence"], a["rule_id"]) == (b["label"], b["score"], b["confidence"], b["rule_id"])

    recs = client.get("/api/recommendations").json()["recommendations"]
    assert len(recs) == 4  # only the newest ACTIVE recommendation per instrument
    for rec in recs:
        assert rec["data_origin"] == "DEMO_SYNTHETIC"
        assert "not real market data" in rec["data_disclaimer"].lower()
        assert rec["label"] != "BUY"  # single data group cannot create a BUY
        assert rec["paper_only"] is True
        assert rec["explanation_text"]
        assert rec["risk_plan"]["probability"] is None
        assert "not investment advice" in rec["explanation_text"]
        detail = client.get(f"/api/recommendations/{rec['prediction_id']}").json()
        assert detail["snapshot"]["payload_sha256"]
        assert detail["lifecycle_status"] == "ACTIVE"

    # Old predictions are kept but SUPERSEDED.
    preds = client.get("/api/ledger/predictions").json()["predictions"]
    assert len(preds) == 8
    statuses = [p["lifecycle_status"] for p in preds]
    assert statuses.count("ACTIVE") == 4 and statuses.count("SUPERSEDED") == 4

    verify = client.get("/api/ledger/verify").json()
    assert verify["ok"] is True and verify["checked"] == 8


def test_scan_supersedes_older_active_record_only_in_live_context(tmp_db, settings):
    scan_service.load_demo_data(tmp_db)
    first = scan_service.run_scan(tmp_db, settings)
    second = scan_service.run_scan(tmp_db, settings)
    active = tmp_db.query("SELECT prediction_id FROM prediction_status WHERE status='ACTIVE'")
    assert len(active) == 4
    old_ids = {r["prediction_id"] for r in first["results"]}
    old = tmp_db.query("SELECT prediction_id FROM prediction_status WHERE status='SUPERSEDED'")
    assert {r["prediction_id"] for r in old} == old_ids
    # The old recommendations are still readable and unchanged.
    detail = scan_service.prediction_detail(tmp_db, first["results"][0]["prediction_id"])
    assert detail is not None
    assert detail["lifecycle_status"] == "SUPERSEDED"
    assert detail["label"] == first["results"][0]["label"]
    assert all(r["prediction_id"] not in old_ids for r in second["results"])


def test_evaluation_uses_future_bars_and_is_idempotent(tmp_db, settings):
    scan_service.load_demo_data(tmp_db)
    inst = [i for i in scan_service.load_instruments(tmp_db) if i.id == "ins_demo_alpha"][0]
    candles = scan_service.load_candles(tmp_db, inst.id)
    # Save a recommendation whose as_of is 15 bars before the end of the stored data.
    from app.core.analysis import analyse_candles

    cut = len(candles) - 15
    rec = analyse_candles(inst, candles[:cut], settings, as_of=iso(candles[cut - 1].open_time))
    pid = scan_service.save_recommendation(tmp_db, rec, inst, horizon_bars=5, horizon_label="SWING")
    due = candles[cut - 1].open_time + timedelta(days=6)
    result = scan_service.evaluate_predictions(tmp_db, now=due)
    assert result["evaluated"] == 1
    outcome = tmp_db.query_one("SELECT * FROM outcomes WHERE prediction_id=?", (pid,))
    assert outcome is not None
    assert outcome["outcome"] in ("WIN", "LOSS", "NEUTRAL")
    assert outcome["status_code"] != "VOID_DATA"
    status = tmp_db.query_one("SELECT status FROM prediction_status WHERE prediction_id=?", (pid,))
    assert status["status"] == "SCORED"
    # Second run creates no duplicate outcome.
    again = scan_service.evaluate_predictions(tmp_db, now=due)
    assert again["evaluated"] == 0
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM outcomes WHERE prediction_id=?", (pid,))["n"] == 1
    sb = scan_service.live_scoreboard(tmp_db)
    assert sb["total_outcomes"] >= 1
    assert sb["probability_shown"] is False
    assert sb["sample_warning"] is True


def test_ledger_verify_detects_tampering_without_auto_repair(tmp_path, settings):
    path = tmp_path / "tamper.db"
    db = Database(path)
    scan_service.load_demo_data(db)
    scan_service.run_scan(db, settings)
    assert scan_service.ledger_verify(db)["ok"] is True
    # Simulate an attacker who disables the trigger and edits a stored snapshot.
    db.execute("DROP TRIGGER prediction_snapshots_no_update")
    db.execute("UPDATE prediction_snapshots SET payload_json = replace(payload_json, '\"label\"', '\"label\":\"BUY\",\"old_label\"') WHERE rowid = 1")
    report = scan_service.ledger_verify(db)
    assert report["ok"] is False
    assert any(e["error"] == "PAYLOAD_HASH_MISMATCH" for e in report["errors"])
    db.close()


def test_risk_calculator_endpoint_matches_engine_and_saves_nothing(client):
    before = client.get("/api/ledger/predictions").json()["predictions"]
    body = {"entry": "500", "atr": "15", "market": "IN_STOCK", "structure_stop": "490", "capital": "100000", "risk_pct": "0.5"}
    r = client.post("/api/risk/calculate", json=body)
    assert r.status_code == 200
    plan = r.json()
    assert plan["actionable"] is True
    assert plan["sizing"]["units"] == "16"
    assert plan["stop"]["method"] == "ATR"
    assert plan["saved"] is False
    assert plan["probability"] is None and plan["ev"] is None
    assert plan["break_even_pct"] is not None
    assert plan["gap_stress"]["total_loss"]
    after = client.get("/api/ledger/predictions").json()["predictions"]
    assert before == after
    # Bad input gives a plain error envelope.
    bad = client.post("/api/risk/calculate", json={"entry": "abc", "atr": "15"})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "BAD_INPUT"


def test_paper_api_flow_idempotency_and_reset(client):
    accounts = client.get("/api/paper/accounts").json()["accounts"]
    assert {a["currency"] for a in accounts} == {"INR", "USDT"}
    assert all(a["paper_only"] for a in accounts)
    client.post("/api/demo/load", json={})
    insts = client.get("/api/instruments").json()["instruments"]
    stock = next(i for i in insts if i["market"] == "IN_STOCK")
    crypto = next(i for i in insts if i["market"] == "CRYPTO")

    # Currency mismatch is blocked.
    r = client.post("/api/paper/orders", json={"account_id": "acc_main_inr", "instrument_id": crypto["id"], "side": "BUY", "quantity": "1", "price": "100"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "CURRENCY_MISMATCH"

    body = {"account_id": "acc_main_inr", "instrument_id": stock["id"], "side": "BUY", "quantity": "1", "price": "100", "idempotency_key": "key-1"}
    r1 = client.post("/api/paper/orders", json=body)
    assert r1.status_code == 200
    o1 = r1.json()
    assert o1["paper_only"] is True and o1["replayed"] is False
    assert o1["order"]["status"] == "FILLED"
    assert o1["fill"]["price"] == "100"
    r2 = client.post("/api/paper/orders", json=body)
    assert r2.status_code == 200
    assert r2.json()["replayed"] is True
    assert r2.json()["order"]["id"] == o1["order"]["id"]

    detail = client.get("/api/paper/accounts/acc_main_inr").json()
    assert len(detail["trades"]) == 1
    assert detail["positions"][0]["quantity"] == "1"
    # Equity = cash after the buy + position marked at the latest stored close.
    assert float(detail["equity"]) == round(float(detail["account"]["cash"]) + float(detail["positions"][0]["market_value"]), 2)
    assert detail["trades"][0]["total_costs"] != "0"
    # Overselling is rejected.
    r = client.post("/api/paper/orders", json={"account_id": "acc_main_inr", "instrument_id": stock["id"], "side": "SELL", "quantity": "5", "price": "100"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INSUFFICIENT_HOLDINGS"

    reset = client.post("/api/paper/accounts/acc_main_inr/reset", json={})
    assert reset.status_code == 200
    new_id = reset.json()["new_account_id"]
    accounts_after = client.get("/api/paper/accounts").json()["accounts"]
    old = next(a for a in accounts_after if a["id"] == "acc_main_inr")
    assert old["status"] == "ARCHIVED"
    new = next(a for a in accounts_after if a["id"] == new_id)
    assert new["status"] == "ACTIVE" and float(new["cash"]) == float(old["starting_cash"])
    # History is kept on the archived account.
    archived_detail = client.get("/api/paper/accounts/acc_main_inr").json()
    assert len(archived_detail["trades"]) == 1


def test_backup_export_and_erase_api(client, tmp_path):
    client.post("/api/demo/load", json={})
    r = client.post("/api/backup/export", json={})
    assert r.status_code == 200
    path = Path(r.json()["path"])
    assert path.exists()
    assert path.parent == tmp_path / "backups"
    assert r.json()["manifest"]["counts"]["instruments"] == 4
    assert r.json()["manifest"]["format"] == "financer-backup-v1"

    r = client.post("/api/privacy/erase", json={"confirm": "no"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
    r = client.post("/api/privacy/erase", json={"confirm": "ERASE"})
    assert r.status_code == 200
    assert r.json()["erased"] is True
    status = client.get("/api/status").json()
    assert status["instruments"] == 0 and status["candles"] == 0
    # The app still works after erase.
    assert client.post("/api/demo/load", json={}).status_code == 200


def test_paper_service_errors_are_plain(tmp_db, settings):
    paper_service.ensure_main_accounts(tmp_db, settings)
    with pytest.raises(PaperError) as exc:
        paper_service.place_order(tmp_db, account_id="missing", instrument_id="x", side="BUY", quantity="1", price="10")
    assert exc.value.code == "ACCOUNT_NOT_FOUND"
    scan_service.load_demo_data(tmp_db)
    with pytest.raises(PaperError) as exc:
        paper_service.place_order(tmp_db, account_id="acc_main_inr", instrument_id="ins_demo_alpha", side="BUY", quantity="0.5", price="100")
    assert exc.value.code == "BAD_STEP"
    with pytest.raises(PaperError) as exc:
        paper_service.place_order(tmp_db, account_id="acc_main_inr", instrument_id="ins_demo_alpha", side="BUY", quantity="1", price="10000000")
    assert exc.value.code == "INSUFFICIENT_CASH"


def test_instrument_without_candles_gets_system_state_not_a_label(tmp_db, settings):
    scan_service.load_demo_data(tmp_db)
    tmp_db.execute(
        "INSERT INTO instruments (id, market, exchange, symbol, name, currency, timezone) VALUES ('ins_broken','IN_STOCK','NSE','BROKEN','Broken','INR','Asia/Kolkata')"
    )
    res = scan_service.run_scan(tmp_db, settings)
    assert res["status"] == "DONE"
    assert res["labels"].get("INSUFFICIENT_DATA") == 1
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM prediction_status WHERE status='ACTIVE'")["n"] == 5
    row = tmp_db.query_one(
        "SELECT label, matched_rule_id FROM recommendations WHERE instrument_id='ins_broken'"
    )
    assert row["label"] == "INSUFFICIENT_DATA"
    assert row["matched_rule_id"] == "R-02"
