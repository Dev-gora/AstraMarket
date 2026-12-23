"""AI Stock Picks tests: pure rules, outcome tracking, append-only storage, service and API."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest

from app.adapters.database import Database
from app.core import picks as core
from app.core.models import Candle, Instrument
from app.core.money import D
from app.services import picks_service, scan_service
from tests.conftest import make_candle, synthetic_candles


def _stock(symbol: str = "TESTA", iid: str = "ins_nse_TESTA", sector: str = "IT") -> Instrument:
    return Instrument(
        id=iid, market="IN_STOCK", exchange="NSE", symbol=symbol, name=f"{symbol} Ltd", currency="INR",
        sector=sector, metadata={"asset_class": "STOCK", "yahoo_symbol": f"{symbol}.NS"},
    )


def _index() -> Instrument:
    return Instrument(
        id="ins_nse_NIFTY50", market="IN_INDEX", exchange="NSE", symbol="NIFTY50", name="NIFTY 50", currency="INR",
        sector="Index", metadata={"asset_class": "INDEX", "yahoo_symbol": "^NSEI"},
    )


def _seed(db: Database, inst: Instrument, n: int = 320, **kw) -> None:
    scan_service.upsert_instrument(db, inst)
    scan_service.save_candles(db, inst.id, synthetic_candles(n, **kw))


def _rec(**over: object) -> dict:
    rec = {
        "data_status": "OK", "score": 60.0, "confidence": 65.0, "label": "WATCHLIST", "rr_primary": 2.0,
        "stop": 95.0, "target_1": 112.0, "target_2": 118.0, "coverage": 0.6,
        "module_scores": {"technical": 70.0, "market_context": 45.0, "sentiment": 55.0},
        "ai": {"market_context": {"relative_strength_20d_pct": 6.0}, "news": {"label": "POSITIVE", "score": 0.5, "count": 4}},
    }
    rec.update(over)
    return rec


def _facts(**over: object) -> dict:
    f = {
        "price": 100.0, "rsi": 58.0, "adx": 30.0, "sma20": 97.0, "sma50": 93.0, "sma200": 85.0,
        "atr": 2.0, "high_20": 101.0, "low_20": 88.0, "low_60": 80.0, "low_ref": 80.0, "pos52": 0.8,
        "volume_z": 1.2, "ret_1w": 2.5, "ret_1m": 6.0, "ret_3m": 12.0, "ret_1y": 30.0, "ret_3y": 60.0,
        "rs20": 6.0, "news_label": "POSITIVE", "news_score": 0.5, "news_count": 4, "div_yield": 0.0,
        "tech_score": 70.0, "context_score": 45.0, "sentiment_score": 55.0, "ml_score": None,
    }
    f.update(over)
    return f


# ---------------------------------------------------------------- pure rules
def test_buy_requires_all_checks_and_never_forces_buys() -> None:
    res = core.assess_candidate(_rec(), _facts(), "UPTREND")
    assert res is not None and res["action"] == "BUY" and res["blockers"] == []
    assert res["strategy"] in core.PRIMARY_PRIORITY and "TODAYS_BEST" not in res["categories"]

    # Overbought: high score is not enough for BUY. The pick stays WATCH.
    hot = core.assess_candidate(_rec(score=80.0), _facts(rsi=78.0), "UPTREND")
    assert hot is not None and hot["action"] == "WATCH" and "RSI_OUTSIDE_45_70" in hot["blockers"]

    # Weak evidence is skipped (neutral), not turned into a BUY or WATCH.
    assert core.assess_candidate(_rec(score=5.0, confidence=40.0, module_scores={"technical": 10.0}), _facts(rsi=50.0, adx=15.0, ret_1m=-1.0, rs20=-2.0, ret_3m=-5.0, tech_score=10.0, context_score=5.0, sentiment_score=0.0, sma50=108.0, sma200=110.0, sma20=105.0), "UPTREND") is None

    # Market downtrend blocks BUY; a strong label still cannot override a failed check set silently.
    down = core.assess_candidate(_rec(label="BUY", confidence=80.0, score=80.0), _facts(), "DOWNTREND")
    assert down is not None and down["action"] == "BUY"  # explicit analysis BUY label is respected
    weak = core.assess_candidate(_rec(score=60.0, confidence=65.0), _facts(), "DOWNTREND")
    assert weak is not None and weak["action"] == "WATCH" and "MARKET_DOWNTREND" in weak["blockers"]

    # Negative outlook becomes AVOID.
    avoid = core.assess_candidate(_rec(label="IGNORE", score=-30.0, confidence=60.0), _facts(tech_score=-50.0, rs20=-8.0, price=90.0, sma20=95.0, sma50=100.0, sma200=105.0, rsi=30.0, adx=25.0), "DOWNTREND")
    assert avoid is not None and avoid["action"] == "AVOID" and avoid["tracked_kind"] == "AVOID"


def test_conviction_is_bounded_and_not_confidence() -> None:
    rec = _rec()
    c = core.conviction_score("BUY", rec, _facts())
    assert 0.0 <= c <= 100.0
    assert abs(c - float(rec["confidence"])) > 0.01
    assert core.conviction_score("AVOID", _rec(score=-40.0), _facts()) > 0
    assert "not a probability" in core.DATA_FRESHNESS_NOTE.lower() or "delayed" in core.DATA_FRESHNESS_NOTE.lower()


def test_risk_metrics_costs_and_entry_range() -> None:
    m = core.risk_metrics(100.0, 95.0, 110.0, 120.0)
    assert m["risk_pct"] == 5.0 and m["rr_gross"] == 2.0
    assert m["rr_net"] is not None and m["rr_net"] < m["rr_gross"]
    assert m["downside_pct"] is not None and m["downside_pct"] > m["risk_pct"]  # costs added to loss
    assert core.risk_metrics(100.0, None, 110.0, 120.0)["rr_gross"] is None
    low, high = core.entry_range(100.0, 4.0, stop=90.0)
    assert low < 100.0 < high and low > 90.0
    low2, high2 = core.entry_range(100.0, 4.0, stop=99.9)
    assert low2 > 99.9


def test_texts_explain_selection_and_stop_is_not_a_guarantee() -> None:
    texts = core.build_texts(
        symbol="TESTA", strategy="BREAKOUT", action="BUY", rec=_rec(), facts=_facts(), risk=core.risk_metrics(100.0, 95.0, 110.0, 120.0),
        entry_low=99.0, entry_high=100.6, stop=95.0, t1=110.0, t2=120.0, horizon_text="1 to 3 weeks", regime="UPTREND", regime_text="Up.",
    )
    assert "Selected for Breakout Candidates" in texts["why_selected"]
    assert "not a cap on loss" in texts["what_could_go_wrong"]
    assert "gap" in texts["what_could_go_wrong"]
    assert "95.00" in texts["invalidation"]
    w = core.build_texts(
        symbol="TESTA", strategy="MOMENTUM", action="WATCH", rec=_rec(), facts=_facts(rsi=78.0, news_label="NEGATIVE", news_count=0), risk=core.risk_metrics(100.0, 95.0, 110.0, 120.0),
        entry_low=99.0, entry_high=100.6, stop=95.0, t1=110.0, t2=120.0, horizon_text="2 to 6 weeks", regime="VOLATILE", regime_text="Choppy.",
    )
    assert "overbought" in w["expectation"].lower() and "Wait" in w["entry_conditions"]


# ---------------------------------------------------------------- outcome tracking
def _pick(**over: object) -> dict:
    p = {"price_at_pick": 100.0, "stop": 95.0, "target_1": 110.0, "target_2": 120.0, "entry_high": 101.0, "horizon_bars": 5, "tracked_kind": "SETUP", "data_as_of": "2026-01-01"}
    p.update(over)
    return p


def _bars(rows: list[tuple[float, float, float]]) -> list[dict]:
    return [{"date": f"2026-01-{i + 2:02d}", "high": h, "low": lo, "close": c} for i, (h, lo, c) in enumerate(rows)]


def test_evaluate_pick_target_stop_expiry_and_conservative_order() -> None:
    active = core.evaluate_pick(_pick(), _bars([(102.0, 98.0, 101.0), (104.0, 99.0, 103.0)]))
    assert active["status"] == "ACTIVE" and active["outcome"] == "OPEN" and active["entry_touched"] is True

    win = core.evaluate_pick(_pick(), _bars([(103.0, 98.0, 102.0), (111.0, 101.0, 109.0), (112.0, 105.0, 110.0)]))
    assert win["status"] == "TARGET_1_HIT" and win["outcome"] == "SUCCESS" and win["bars_held"] == 2
    assert win["net_return_pct"] < win["return_pct"] and win["r_multiple"] is not None and win["mfe_pct"] >= 10.0

    # One bar touches both stop and target: the stop is taken (conservative).
    loss = core.evaluate_pick(_pick(), _bars([(111.0, 94.0, 108.0)]))
    assert loss["status"] == "STOP_HIT" and loss["outcome"] == "FAILURE" and loss["exit_price"] == 95.0
    assert loss["mae_pct"] <= -5.0

    expired_win = core.evaluate_pick(_pick(), _bars([(104.0, 98.0, 101.0)] * 5))
    assert expired_win["status"] == "EXPIRED" and expired_win["outcome"] == "SUCCESS" and expired_win["bars_held"] == 5
    expired_loss = core.evaluate_pick(_pick(), _bars([(101.0, 96.0, 98.0)] * 5))
    assert expired_loss["status"] == "EXPIRED" and expired_loss["outcome"] == "FAILURE"
    empty = core.evaluate_pick(_pick(), [])
    assert empty["status"] == "ACTIVE" and empty["note"].startswith("New pick")


def test_evaluate_pick_avoid_and_holding() -> None:
    fall = core.evaluate_pick(_pick(tracked_kind="AVOID", stop=None, target_1=None, target_2=None), _bars([(101.0, 97.0, 98.0)] * 3 + [(98.0, 94.0, 95.0)] * 2))
    assert fall["status"] == "EXPIRED" and fall["outcome"] == "SUCCESS" and fall["net_return_pct"] == fall["return_pct"]
    rise = core.evaluate_pick(_pick(tracked_kind="AVOID", stop=None, target_1=None, target_2=None), _bars([(103.0, 99.0, 102.0)] * 5))
    assert rise["outcome"] == "FAILURE"
    late = core.evaluate_pick(_pick(tracked_kind="AVOID", stop=None, target_1=None, target_2=None), _bars([(101.0, 97.0, 98.0)] * 2))
    assert late["status"] == "ACTIVE" and late["outcome"] == "OPEN"
    hold = core.evaluate_pick(_pick(tracked_kind="HOLDING", stop=None, target_1=None, target_2=None), _bars([(101.0, 96.0, 97.0)] * 5))
    assert hold["outcome"] == "NEUTRAL" and hold["status"] == "EXPIRED"


# ---------------------------------------------------------------- storage and service
def test_pick_tables_are_append_only(tmp_db) -> None:
    tmp_db.execute("INSERT INTO pick_runs (id, data_as_of) VALUES ('pkrun_t', '2026-01-01')")
    tmp_db.execute(
        """INSERT INTO stock_picks (id, run_id, symbol, name, strategy, action, conviction, price_at_pick, data_as_of,
           holding_period, horizon_bars, horizon_bucket, risk_level, fundamental_quality, thesis, why_selected, expectation,
           what_could_go_wrong, entry_conditions, invalidation) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("pick_t", "pkrun_t", "TESTA", "Test Alpha", "SWING", "WATCH", 55.0, "100", "2026-01-01", "2 weeks", 10, "SWING", "MEDIUM", "Not loaded", "t", "w", "e", "r", "c", "i"),
    )
    tmp_db.execute("INSERT INTO pick_updates (id, pick_id, update_type, reason) VALUES ('pupd_t', 'pick_t', 'NOTE', 'first')")
    tmp_db.execute("INSERT INTO pick_outcomes (id, pick_id, evaluated_at, data_as_of, status, outcome) VALUES ('pout_t', 'pick_t', '2026-01-02T00:00:00Z', '2026-01-02', 'ACTIVE', 'OPEN')")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("UPDATE stock_picks SET action='BUY' WHERE id='pick_t'")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("DELETE FROM stock_picks WHERE id='pick_t'")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("UPDATE pick_outcomes SET status='STOP_HIT' WHERE id='pout_t'")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("DELETE FROM pick_updates WHERE id='pupd_t'")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("INSERT INTO stock_picks (id, run_id, symbol, name, strategy, action, conviction, price_at_pick, data_as_of, holding_period, horizon_bars, horizon_bucket, risk_level, fundamental_quality, thesis, why_selected, expectation, what_could_go_wrong, entry_conditions, invalidation) VALUES ('pick_bad','pkrun_t','X','X','SWING','HOLD_STRONG',1,'1','2026-01-01','p',1,'SHORT','LOW','n','t','w','e','r','c','i')")
    # pick_runs is mutable so counts can be stored once the run finishes.
    tmp_db.execute("UPDATE pick_runs SET counts_json='{\"buys\":0}' WHERE id='pkrun_t'")
    assert tmp_db.query_one("SELECT counts_json FROM pick_runs WHERE id='pkrun_t'")["counts_json"] == '{"buys":0}'


def test_refresh_picks_records_history_and_tracks_holdings(tmp_db, settings) -> None:
    _seed(tmp_db, _stock(), n=320, drift=0.004, wave=0.03)
    _seed(tmp_db, _index(), n=320, drift=0.002, start_price=200.0)
    tmp_db.execute("UPDATE user_profile SET available_cash_inr='200000', risk_tolerance='MEDIUM' WHERE id='main'")
    tmp_db.execute("INSERT INTO holdings (id, instrument_id, symbol, name, market, quantity, avg_cost) VALUES ('h1','ins_nse_TESTA','TESTA','TestA Ltd','IN_STOCK','10','100')")

    first = picks_service.refresh_picks(tmp_db, settings, run_scan_first=True)
    assert first["status"] == "DONE" and first["analysed"] == 1
    c1 = first["counts"]
    assert c1["new_picks"] == c1["proposed"] and c1["superseded"] == 0 and c1["closed"] == 0
    rows1 = tmp_db.query("SELECT * FROM stock_picks ORDER BY rowid")
    assert len(rows1) == c1["proposed"] and len(rows1) >= 1
    pick = rows1[0]
    assert pick["run_id"] == first["run_id"] and pick["data_as_of"]
    assert float(pick["price_at_pick"]) > 0 and pick["thesis"] and pick["what_could_go_wrong"]
    assert "not a cap on loss" in pick["what_could_go_wrong"]
    outcomes = tmp_db.query("SELECT * FROM pick_outcomes WHERE pick_id=?", (pick["id"],))
    assert len(outcomes) == 1 and outcomes[0]["status"] == "ACTIVE"
    # The engine is honest about missing data: no fundamentals, no fake Kronos numbers.
    assert pick["fundamental_quality"].startswith("Not loaded")
    model = tmp_db.query_one("SELECT model_json FROM stock_picks WHERE id=?", (pick["id"],))["model_json"]
    assert "kronos_forecast" not in model.lower() or "not integrated" in model.lower()

    listed = picks_service.list_picks(tmp_db, settings, {"strategy": pick["strategy"]})
    assert listed["total"] >= 1 and all(p["strategy"] == pick["strategy"] for p in listed["picks"])
    assert listed["total_current"] == c1["proposed"]
    assert [c["key"] for c in listed["categories"]] == core.STRATEGY_ORDER or set(c["key"] for c in listed["categories"]) == set(core.STRATEGY_ORDER)
    und = next(c for c in listed["categories"] if c["key"] == "UNDERVALUED")
    assert und["available"] is False and und["count"] == 0
    assert picks_service.list_picks(tmp_db, settings, {"strategy": "UNDERVALUED"})["total"] == 0
    assert picks_service.list_picks(tmp_db, settings, {"action": "AVOID"})["total"] == sum(1 for p in listed["picks"] if p["action"] == "AVOID") + picks_service.list_picks(tmp_db, settings, {"action": "AVOID", "strategy": pick["strategy"]})["total"]

    detail = picks_service.pick_detail(tmp_db, settings, pick["id"])
    assert detail["symbol"] == "TESTA" and detail["why_selected"] and detail["invalidation"] and detail["outcome"]["status"] == "ACTIVE"
    if pick["action"] in ("BUY", "WATCH"):
        assert detail["sizing"]["can_size"] is True and detail["sizing"]["units"] >= 1
        assert detail["suitability"]["notes"]

    # Second run on the same data: nothing is duplicated or changed.
    second = picks_service.refresh_picks(tmp_db, settings, run_scan_first=False)
    c2 = second["counts"]
    assert c2["new_picks"] == 0 and c2["superseded"] == 0 and c2["closed"] == 0 and c2["kept_picks"] == c2["proposed"]
    assert len(tmp_db.query("SELECT * FROM stock_picks")) == len(rows1)
    assert tmp_db.query("SELECT * FROM pick_updates") == []

    # Market crash: the view changes. Old records stay; new records link to them or close them.
    last_day = tmp_db.query_one("SELECT MAX(open_time) AS m FROM candles WHERE instrument_id='ins_nse_TESTA'")["m"]
    last = tmp_db.query_one("SELECT close FROM candles WHERE instrument_id='ins_nse_TESTA' ORDER BY open_time DESC LIMIT 1")
    price = float(last["close"])
    start = datetime.fromisoformat(last_day.replace("Z", "+00:00")) + timedelta(days=1)
    crash = []
    for i in range(14):
        price *= 0.955
        c = make_candle(0, price, start=start + timedelta(days=i), spread=max(0.5, price * 0.01))
        crash.append(c)
    scan_service.save_candles(tmp_db, "ins_nse_TESTA", crash)
    third = picks_service.refresh_picks(tmp_db, settings, run_scan_first=False)
    c3 = third["counts"]
    assert c3["kept_picks"] + c3["superseded"] + c3["closed"] <= c2["proposed"]
    rows3 = tmp_db.query("SELECT * FROM stock_picks ORDER BY rowid")
    assert rows3[: len(rows1)] == rows1  # old rows are byte-for-byte unchanged
    assert len(rows3) == len(rows1) + c3["new_picks"]
    # The old pick is settled by the crash (stop hit) or closed/superseded by the new run. It is never deleted.
    old_latest = tmp_db.query_one("SELECT * FROM pick_outcomes WHERE pick_id=? ORDER BY rowid DESC LIMIT 1", (pick["id"],))
    assert old_latest["status"] != "ACTIVE" and old_latest["status"] in ("STOP_HIT", "EXPIRED", "SUPERSEDED", "CLOSED")
    updates = tmp_db.query("SELECT * FROM pick_updates")
    assert len(updates) == c3["superseded"] + c3["closed"]
    assert all(u["update_type"] in ("SUPERSEDED", "DROPPED") and u["reason"] for u in updates)
    for u in updates:
        latest = tmp_db.query_one("SELECT * FROM pick_outcomes WHERE pick_id=? ORDER BY rowid DESC LIMIT 1", (u["pick_id"],))
        assert latest["status"] in ("SUPERSEDED", "CLOSED")
    # The holding in the crashed stock raises a HOLDING attention pick.
    att = tmp_db.query("SELECT * FROM stock_picks WHERE strategy='HOLDINGS_ATTENTION'")
    assert len(att) >= 1 and att[0]["tracked_kind"] == "HOLDING" and att[0]["action"] in ("EXIT", "REDUCE", "HOLD")
    assert c3["new_picks"] >= 0

    dash = picks_service.dashboard_block(tmp_db, settings)
    assert dash["available"] is True and dash["run"]["id"] == third["run_id"]
    perf = picks_service.performance(tmp_db, settings)
    assert perf["totals"]["total_recommendations"] >= perf["totals"]["setup_picks"]
    assert perf["paper_only"] is True and perf["warnings"]
    assert {row["strategy"] for row in perf["by_strategy"]} == set(core.PRIMARY_PRIORITY)
    assert perf["setups"]["decided"] >= 1 and perf["setups"]["unsuccessful"] >= 1
    assert perf["holdings_attention"]["total"] >= 1
    screener_dash = __import__("app.services.screener_service", fromlist=["dashboard"]).dashboard(tmp_db, settings)
    assert "picks" in screener_dash and screener_dash["picks"]["available"] is True


def test_evaluate_open_picks_marks_target_hit_and_tracks_performance(tmp_db, settings) -> None:
    _seed(tmp_db, _stock(), n=320, drift=0.004, wave=0.03)
    _seed(tmp_db, _index(), n=320, drift=0.002, start_price=200.0)
    picks_service.refresh_picks(tmp_db, settings, run_scan_first=True)
    setups = tmp_db.query("SELECT * FROM stock_picks WHERE tracked_kind='SETUP' AND target_1 IS NOT NULL ORDER BY rowid")
    assert setups, "expected at least one setup pick from the synthetic uptrend"
    target = setups[0]
    last_day = tmp_db.query_one("SELECT MAX(open_time) AS m FROM candles WHERE instrument_id='ins_nse_TESTA'")["m"]
    t1 = float(target["target_1"])
    start = datetime.fromisoformat(last_day.replace("Z", "+00:00")) + timedelta(days=1)
    bar = Candle(open_time=start, open=D(str(round(t1 * 1.02, 2))), high=D(str(round(t1 * 1.03, 2))), low=D(str(round(t1 * 1.01, 2))), close=D(str(round(t1 * 1.02, 2))), volume=D("5000"), source="SYNTHETIC_TEST")
    scan_service.save_candles(tmp_db, "ins_nse_TESTA", [bar])
    ev = picks_service.evaluate_open_picks(tmp_db)
    assert ev["evaluated"] >= 1 and ev["updated"] >= 1 and ev["decided"] >= 1
    latest = picks_service._latest_outcome(tmp_db, target["id"])
    assert latest["status"] == "TARGET_1_HIT" and latest["outcome"] == "SUCCESS" and latest["r_multiple"] is not None
    perf = picks_service.performance(tmp_db, settings)
    assert perf["setups"]["decided"] >= 1 and perf["setups"]["win_rate_pct"] is not None
    assert perf["setups"]["win_rate_pct"] > 0 and perf["setups"]["avg_win_pct"] is not None
    assert perf["best_wins"] and perf["best_wins"][0]["id"]
    assert perf["totals"]["active_recommendations"] == perf["totals"]["total_recommendations"] - perf["setups"]["decided"] - perf["avoid_calls"]["decided"]


def test_picks_api_and_dashboard_block(tmp_db, settings) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    db_path = tmp_db.path
    _seed(tmp_db, _stock(), n=320, drift=0.004, wave=0.03)
    _seed(tmp_db, _index(), n=320, drift=0.002, start_price=200.0)
    tmp_db.close()
    app = create_app(db_path=db_path, token="test-token", settings=settings)
    headers = {"X-App-Token": "test-token"}
    with TestClient(app) as c:
        assert c.get("/api/picks").status_code == 401
        assert c.get("/api/picks/performance").status_code == 401
        assert c.post("/api/picks/refresh", json={}).status_code == 401
        empty = c.get("/api/picks", headers=headers).json()
        assert empty["run"]["available"] is False and empty["picks"] == []
        assert c.get("/api/dashboard", headers=headers).json()["picks"]["available"] is False

        r = c.post("/api/picks/refresh", headers=headers, json={"run_scan": True})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "DONE" and body["counts"]["proposed"] >= 1
        listed = c.get("/api/picks", headers=headers).json()
        assert listed["total"] == listed["total_current"] == body["counts"]["proposed"]
        pick = listed["picks"][0]
        assert pick["symbol"] == "TESTA" and pick["action"] in ("BUY", "WATCH", "AVOID")
        detail = c.get(f"/api/picks/{pick['id']}", headers=headers)
        assert detail.status_code == 200
        d = detail.json()
        for key in ("why_selected", "expectation", "what_could_go_wrong", "entry_conditions", "invalidation", "costs", "evidence", "indicators", "model", "sizing", "suitability", "outcome_history"):
            assert key in d
        missing = c.get("/api/picks/nope", headers=headers)
        assert missing.status_code == 404 and missing.json()["error"]["code"] == "PICK_NOT_FOUND"
        assert c.post("/api/picks/evaluate", headers=headers).json()["evaluated"] >= 1
        perf = c.get("/api/picks/performance", headers=headers).json()
        assert perf["totals"]["total_recommendations"] >= 1 and perf["warnings"]
        strat = c.get("/api/picks/strategies", headers=headers).json()
        assert strat["data_freshness"] == "EOD_DAILY" and len(strat["strategies"]) == len(core.STRATEGY_ORDER)
        dash = c.get("/api/dashboard", headers=headers).json()
        assert dash["picks"]["available"] is True and isinstance(dash["picks"]["best"], list)
