"""Live screen tests: ported engine rules, money protection, replay, API and licence notice."""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.live import brokers as brokers_mod
from app.live import feed as F
from app.live import ideas as I
from app.live import market as M
from app.live import replay as RP
from app.live import service as SVC
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent
LIVE_DIR = ROOT / "app" / "live"
TOKEN = "live-test-token"


# ---------------------------------------------------------------- helpers
def _read_bull():
    return {"struct": {"type": "CHoCH", "dir": "bull", "today": True, "time": "10:15", "level": 99.8}, "vwap": 99.0,
            "atr": 0.6, "ob": None, "fvg": None}


def _read_bear():
    return {"struct": {"type": "BOS", "dir": "bear", "today": True, "time": "10:10", "level": 100.4}, "vwap": 101.0,
            "atr": 0.6, "ob": None, "fvg": None}


def bull_row(sym: str = "AAA", **kw):
    row = {"sym": sym, "name": sym + " Ltd", "sector": "IT", "ltp": 100.0, "pct": 1.5, "from_open": 1.2, "disp": 0.8,
           "value_cr": 120.0, "vol": 500000, "vol_ratio": 2.1, "press": {"buy": 60, "sell": 40},
           "bars": [[100.2, 100.0, 99.6, 100.0]], "read": _read_bull(), "pdh": 101.0, "pdl": 98.0, "liq": []}
    row.update(kw)
    return row


def bear_row(sym: str = "BBB", **kw):
    row = {"sym": sym, "name": sym + " Ltd", "sector": "PHARMA", "ltp": 100.0, "pct": -1.5, "from_open": -1.2, "disp": -0.8,
           "value_cr": 80.0, "vol": 300000, "vol_ratio": 1.7, "press": {"buy": 35, "sell": 65},
           "bars": [[100.2, 100.3, 100.0, 100.0]], "read": _read_bear(), "pdh": 102.0, "pdl": 99.0, "liq": []}
    row.update(kw)
    return row


def _indices():
    return {"NIFTY": {"pct": 0.3, "ltp": 24000.0, "read": {}}, "BANKNIFTY": {"pct": 0.1, "ltp": 52000.0, "read": {}}}


def _frame(rows=None, epoch=None):
    rows = rows if rows is not None else [bull_row(), bear_row()]
    return {"time": "2026-12-22T10:30:00+05:30", "epoch": epoch if epoch is not None else time.time(),
            "stocks": rows, "indices": _indices(), "sectors": [{"name": "IT", "pct": 1.5, "up": 1, "down": 0, "n": 1},
                                                               {"name": "PHARMA", "pct": -1.5, "up": 0, "down": 1, "n": 1}]}


@pytest.fixture
def live_dir(tmp_path, monkeypatch):
    d = tmp_path / "live"
    d.mkdir()
    monkeypatch.setattr(M, "data_dir", lambda: d)
    monkeypatch.setattr(M, "holidays", lambda: set(), raising=False)
    return d


# ---------------------------------------------------------------- licence and attribution
def test_licence_and_attribution_are_kept():
    lic = (LIVE_DIR / "LICENSE_market-lab.txt").read_text(encoding="utf-8")
    assert "MIT License" in lic and "Market Lab" in lic
    for name in ("smc.py", "structure.py", "replay.py", "brokers.py", "market.py", "feed.py"):
        text = (LIVE_DIR / name).read_text(encoding="utf-8")
        assert "Market Lab" in text and "MIT" in text, name
    for rel in ("app/web/static/live.js", "app/live/__init__.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Market Lab" in text and "MIT" in text, rel


def test_live_engine_has_no_order_functions():
    for path in LIVE_DIR.glob("*.py"):
        low = path.read_text(encoding="utf-8").lower()
        assert "place_order" not in low and "placeorder" not in low and "cancel_order" not in low, path.name
    assert hasattr(brokers_mod.Angel, "login") and hasattr(brokers_mod.Angel, "ws")
    card = brokers_mod.Angel().card()
    assert [f["key"] for f in card["fields"]] == ["api_key", "client_code", "mpin", "totp_secret"]
    assert all(f["secret"] for f in card["fields"] if f["key"] in ("api_key", "mpin", "totp_secret"))
    assert card["steps"] and any("Test and save keys" in x for x in card["steps"])
    assert any("never place an order" in x.lower() for x in card["steps"])


# ---------------------------------------------------------------- idea rules
def test_net_reward_risk_uses_costs():
    rr, risk, reward, cost = I.net_reward_risk(100.05, 99.45, 101.25, "BUY")
    assert cost == pytest.approx(0.10005)
    assert risk == pytest.approx(0.6 + 0.10005)
    assert reward == pytest.approx(1.2 - 0.10005)
    assert rr == pytest.approx(reward / risk)
    assert rr < 2.0  # costs cut the gross 2:1


def test_ideas_qualify_rank_and_carry_plain_fields():
    rows = [bull_row("AAA"), bear_row("BBB")]
    built = I.build_ideas(rows, _indices(), capital=100000, risk_pct=0.5)
    assert len(built["buy"]) == 1 and len(built["sell"]) == 1
    buy = built["buy"][0]
    for k in ("sym", "side", "instruction", "entry", "target", "stop", "qty", "risk_rs", "cost_rs", "net_rr", "quality",
              "score", "reasons", "status" if "status" in buy else "practice_only"):
        assert k in buy, k
    assert buy["side"] == "BUY" and buy["entry"] > buy["ltp"] and buy["target"] > buy["entry"] > buy["stop"]
    assert buy["qty"] > 0 and buy["qty"] * buy["entry"] <= 100000 * 0.20 + 1
    assert buy["risk_rs"] <= 100000 * 0.005 + 1
    assert buy["net_rr"] >= I.MIN_NET_RR and buy["quality"] >= I.MIN_QUALITY and buy["practice_only"] is True
    assert 1 <= len(buy["reasons"]) <= 3
    assert "Buy only if" in buy["instruction"] and "stop loss" in buy["instruction"].lower()
    sell = built["sell"][0]
    assert sell["side"] == "SELL" and sell["entry"] < sell["ltp"] and sell["target"] < sell["entry"] < sell["stop"]
    assert sell["instruction"].startswith("Do not buy this stock today")


def test_ideas_rank_by_score_and_cap_at_five():
    rows = [bull_row(f"B{i}", pct=1.0 + i * 0.2, from_open=0.9 + i * 0.2, disp=0.5 + i * 0.1) for i in range(8)]
    built = I.build_ideas(rows, _indices(), capital=500000, risk_pct=0.5)
    assert len(built["buy"]) == I.MAX_IDEAS
    scores = [i["score"] for i in built["buy"]]
    assert scores == sorted(scores, reverse=True)
    syms = [i["sym"] for i in built["buy"]]
    assert "B7" in syms and len(set(syms)) == len(syms)


def test_no_idea_when_nothing_qualifies():
    weak = bull_row("WEAK", press={"buy": 20, "sell": 80})           # heavy selling pressure blocks a buy
    below_vwap = bull_row("LOW", read={**_read_bull(), "vwap": 101.0})  # price below VWAP blocks a buy
    wrong_dir = bull_row("MIX", read={**_read_bull(), "struct": {"type": "BOS", "dir": "bear", "today": True}})
    built = I.build_ideas([weak, below_vwap, wrong_dir], _indices(), capital=100000, risk_pct=0.5)
    assert built["buy"] == [] and built["sell"] == []


def test_wide_stop_or_low_reward_risk_is_rejected():
    wide = bull_row("WIDE", read={**_read_bull(), "atr": 3.0})  # stop 3% away: too wide for intraday
    built = I.build_ideas([wide], _indices(), capital=100000, risk_pct=0.5)
    assert built["buy"] == []


# ---------------------------------------------------------------- idea log
def test_idea_log_records_status_and_result():
    idea = {"id": "AAA-BUY-10005", "sym": "AAA", "name": "AAA Ltd", "sector": "IT", "side": "BUY", "entry": 100.05,
            "target": 101.25, "stop": 99.45, "qty": 100, "risk_rs": 60.0, "cost_rs": 10.0, "net_rr": 1.57,
            "quality": 80.0, "score": 68.0, "reasons": ["Trend up."], "ltp": 100.0}
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        log = I.IdeaLog(Path(td) / "ideas.json")
        day = "2026-12-22"
        e = log.record([idea], [{"sym": "AAA", "ltp": 100.0}], day, "10:30", 75)
        assert len(e) == 1 and e[0]["status"] == "NEW" and e[0]["progress"] == "NEW"
        # same idea again is not logged twice
        e = log.record([idea], [{"sym": "AAA", "ltp": 100.0}], day, "10:31", 76)
        assert len(e) == 1
        # price crosses entry: idea becomes open
        e = log.record([], [{"sym": "AAA", "ltp": 100.10}], day, "10:32", 77)
        assert e[0]["progress"] == "OPEN" and e[0]["opened_at"] == "10:32"
        # price reaches target: result is stored in R and rupees
        e = log.record([], [{"sym": "AAA", "ltp": 101.30}], day, "10:40", 85)
        assert e[0]["status"] == "TARGET_HIT" and e[0]["progress"] == "CLOSED"
        assert e[0]["result_r"] > 0 and e[0]["result_rs"] > 0 and e[0]["exit_price"] == 101.25
        s = I.IdeaLog.day_summary(e, [{"sym": "AAA", "ltp": 101.30}])
        assert s["wins"] == 1 and s["shown"] == 1 and s["day_rs"] > 0
        # untriggered idea expires at the close with zero result
        idea2 = {**idea, "id": "ZZZ-BUY-50", "sym": "ZZZ", "entry": 50.0, "target": 51.0, "stop": 49.5}
        log.record([idea2], [{"sym": "ZZZ", "ltp": 50.0}], day, "11:00", 105)
        closed = log.close_session(day, [{"sym": "ZZZ", "ltp": 50.0}])
        z = [r for r in closed if r["sym"] == "ZZZ"][0]
        assert z["status"] == "EXPIRED" and z["result_r"] == 0.0


# ---------------------------------------------------------------- live money protection (no network)
def _fixed_now(hour: int, minute: int):
    return datetime(2026, 12, 22, hour, minute, 0, tzinfo=M.IST)


def _live_view(monkeypatch, now, frame_epoch=None, rows=None):
    monkeypatch.setattr(M, "now_ist", lambda: now)
    monkeypatch.setattr(F, "STATE", {"epoch": frame_epoch if frame_epoch is not None else time.time(), "errors": 0,
                                     "running": True, "slow_until": 0, "stocks": {"AAA": {}, "BBB": {}}})
    return SVC.build_view(_frame(rows=rows, epoch=frame_epoch), settings=load_settings(), db=None)


def test_live_open_market_shows_logs_and_marks_practice_only(live_dir, monkeypatch):
    v = _live_view(monkeypatch, _fixed_now(10, 30))
    ideas = v["ideas"]
    assert ideas["hidden"] is False and ideas["reason"] is None
    assert len(ideas["buy"]) == 1 and len(ideas["sell"]) == 1
    assert all(i["practice_only"] is True and i["status"] == "NEW" for i in ideas["buy"] + ideas["sell"])
    assert ideas["practice_note"].startswith("PRACTICE ONLY")
    assert v["log"]["saved"] is True and v["log"]["summary"]["shown"] == 2 and len(v["log"]["today"]) == 2
    assert (live_dir / "ideas.json").exists()
    assert v["status"]["market"] == "open" and v["status"]["label"] == "DELAYED"
    assert v["capital"]["source"] == "settings" and v["capital"]["daily_loss_limit"] == round(v["capital"]["capital"] * 0.02)


def test_live_stale_or_failed_feed_hides_new_ideas(live_dir, monkeypatch):
    v = _live_view(monkeypatch, _fixed_now(10, 30), frame_epoch=time.time() - (I.STALE_FEED_SECONDS + 30))
    assert v["ideas"]["hidden"] is True and v["ideas"]["buy"] == [] and v["ideas"]["sell"] == []
    assert "old or failed" in v["ideas"]["reason"] and "hidden" in v["ideas"]["reason"].lower()
    F.STATE["slow_until"] = time.time() + 60
    v2 = SVC.build_view(_frame(), settings=load_settings(), db=None)
    assert v2["ideas"]["hidden"] is True and "slow down" in v2["ideas"]["reason"]
    # no prices at all
    v3 = SVC.build_view(_frame(rows=[]), settings=load_settings(), db=None)
    assert v3["ideas"]["hidden"] is True and "no prices" in v3["ideas"]["reason"]


def test_live_closed_market_hides_new_ideas(live_dir, monkeypatch):
    v = _live_view(monkeypatch, _fixed_now(16, 0))
    assert v["ideas"]["hidden"] is True and "closed" in v["ideas"]["reason"].lower() and v["ideas"]["buy"] == []
    assert "Replay" in v["ideas"]["reason"]


def test_live_late_session_blocks_new_entries(live_dir, monkeypatch):
    v = _live_view(monkeypatch, _fixed_now(14, 50))
    assert v["ideas"]["hidden"] is True and "2:45 PM" in v["ideas"]["reason"]
    assert v["ideas"]["buy"] == [] and v["ideas"]["sell"] == []
    v2 = _live_view(monkeypatch, _fixed_now(15, 5))
    assert v2["ideas"]["hidden"] is True and "3:15 PM" in v2["ideas"]["reason"]


def test_live_open_ideas_get_close_before_square_off_alert(live_dir, monkeypatch):
    day = "2026-12-22"
    # an idea that opened earlier today and is still open
    (live_dir / "ideas.json").write_text(json.dumps({"ideas": [{
        "id": "AAA-BUY-10005", "sym": "AAA", "date": day, "side": "BUY", "entry": 100.05, "target": 400.0, "stop": 50.0,
        "qty": 10, "risk_rs": 60.0, "progress": "OPEN", "status": "OPEN", "opened_at": "10:35", "result_r": None,
        "result_rs": None, "last_ltp": 100.5, "closed_at": None, "exit_price": None}]}), encoding="utf-8")
    v = _live_view(monkeypatch, _fixed_now(15, 5))
    assert v["ideas"]["hidden"] is True  # too late for new entries
    assert len(v["ideas"]["open"]) == 1 and "square-off" in v["ideas"]["open"][0]["instruction"]
    assert v["alert"] and "3:00 PM" in v["alert"] and "3:15 PM" in v["alert"]


def test_live_daily_loss_limit_stops_new_ideas(live_dir, monkeypatch):
    day = "2026-12-22"
    cap = SVC._capital(load_settings(), None)
    loss = -(cap["daily_loss_limit"] + 10)
    (live_dir / "ideas.json").write_text(json.dumps({"ideas": [{
        "id": "OLD-BUY-1", "sym": "ZZZ", "date": day, "side": "BUY", "entry": 100.0, "target": 103.0, "stop": 99.0,
        "qty": 100, "risk_rs": 100.0, "progress": "CLOSED", "status": "STOP_HIT", "result_r": loss / 100.0,
        "result_rs": loss, "last_ltp": 99.0, "closed_at": "10:00"}]}), encoding="utf-8")
    v = _live_view(monkeypatch, _fixed_now(11, 0))
    assert v["ideas"]["hidden"] is True and "Daily loss limit hit" in v["ideas"]["reason"]
    assert v["ideas"]["buy"] == [] and v["ideas"]["sell"] == []
    assert v["log"]["summary"]["day_rs"] <= -cap["daily_loss_limit"]


# ---------------------------------------------------------------- replay (bundled sample, offline)
def test_replay_sample_updates_cards_and_hides_after_cutoff(live_dir):
    dates = RP.dates()
    assert "2026-12-22" in dates and len(dates) >= 1
    v = SVC.replay_frame("2026-12-22", 120, load_settings(), None)
    assert v["mode"] == "replay" and v["status"]["label"] == "REPLAY" and v["status"]["market"] == "replay"
    ideas = v["ideas"]
    assert ideas["hidden"] is False
    assert len(ideas["buy"]) >= 1 and len(ideas["sell"]) >= 1
    assert len(ideas["buy"]) <= I.MAX_IDEAS and len(ideas["sell"]) <= I.MAX_IDEAS
    for card in ideas["buy"] + ideas["sell"]:
        assert card["status"] in ("NEW", "OPEN", "TARGET_HIT", "STOP_HIT", "BELOW_STOP", "ABOVE_STOP")
        assert card["instruction"] and 1 <= len(card["reasons"]) <= 3 and card["qty"] >= 1 and card["risk_rs"] > 0
    # replay log is not saved; replay never writes ideas
    assert v["log"]["saved"] is False and not (live_dir / "ideas.json").exists()
    # the tape moves: cards at a later minute are not identical to the earlier frame
    v2 = SVC.replay_frame("2026-12-22", 200, load_settings(), None)
    assert v2["ideas"]["hidden"] is False
    sig = lambda x: [(i["sym"], i["side"], i["entry"], i["status"]) for i in x["ideas"]["buy"] + x["ideas"]["sell"]]  # noqa: E731
    assert sig(v) != sig(v2)
    # board, most traded and sectors are filled in
    assert len(v["board"]) >= 20 and v["most_traded"]["by_value"] and v["most_traded"]["by_volume"]
    assert v["sectors"] and v["most_traded"]["note"].startswith("Buying / selling pressure is an estimate")
    # late in the session: no new ideas, reason given
    late = SVC.replay_frame("2026-12-22", 345, load_settings(), None)
    assert late["ideas"]["hidden"] is True and "2:45 PM" in late["ideas"]["reason"]
    assert late["ideas"]["buy"] == [] and late["ideas"]["sell"] == []


def test_replay_chart_has_candles_order_blocks_vwap_and_idea_levels(live_dir):
    v = SVC.replay_frame("2026-12-22", 120, load_settings(), None)
    sym = (v["ideas"]["buy"] + v["ideas"]["sell"])[0]["sym"]
    c = SVC.chart(sym, "5m", "2026-12-22", 120)
    assert "error" not in c and c["sym"] == sym
    assert len(c["candles"]) == 24
    assert all({"time", "open", "high", "low", "close", "volume"} <= set(k) for k in c["candles"][:1])
    rd = c["read"]
    assert rd["vwap"] is not None and rd["chart"]["vwap"] and rd["structure"]["last"] is not None
    assert isinstance(rd["chart"]["obs"], list) and isinstance(rd["order_blocks"], list)
    assert "liquidity" in rd and c["ltp"] > 0 and c["prev"] > 0
    assert SVC.chart("RELIANCE", "5m", "2026-12-22", 120)["sym"] == "RELIANCE"
    assert "error" in SVC.chart("NOTREAL", "5m", "2026-12-22", 120)


# ---------------------------------------------------------------- API
@pytest.fixture
def client(tmp_path, live_dir):
    app = create_app(db_path=tmp_path / "live.db", token=TOKEN, settings=load_settings())
    with TestClient(app) as c:
        c.headers.update({"X-App-Token": TOKEN})
        yield c
    app.state.db.close()


def test_api_live_snapshot_replay_dates_and_chart(client):
    r = client.get("/api/live/snapshot")
    assert r.status_code == 200
    d = r.json()
    for k in ("mode", "status", "ideas", "most_traded", "board", "sectors", "log", "capital", "clock"):
        assert k in d, k
    assert d["mode"] == "live" and d["practice_only"] is True
    assert d["ideas"]["hidden"] is True  # no feed threads in tests: no prices yet
    assert d["ideas"]["reason"]
    assert client.get("/api/live/snapshot").status_code == 200

    dates = client.get("/api/live/replay/dates")
    assert dates.status_code == 200 and "2026-12-22" in dates.json()["dates"]

    rp = client.get("/api/live/replay", params={"date": "2026-12-22", "m": 120})
    assert rp.status_code == 200
    body = rp.json()
    assert body["mode"] == "replay" and body["ideas"]["hidden"] is False
    assert len(body["ideas"]["buy"]) >= 1 and len(body["ideas"]["sell"]) >= 1

    bad = client.get("/api/live/replay", params={"date": "22-12-2026", "m": 120})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "BAD_REPLAY"

    sym = (body["ideas"]["buy"] + body["ideas"]["sell"])[0]["sym"]
    ch = client.get("/api/live/chart", params={"sym": sym, "tf": "5m", "date": "2026-12-22", "m": 120})
    assert ch.status_code == 200 and len(ch.json()["candles"]) == 24
    bad_ch = client.get("/api/live/chart", params={"sym": "bad sym!", "tf": "5m"})
    assert bad_ch.status_code == 200 and "error" in bad_ch.json()

    src = client.get("/api/live/source")
    assert src.status_code == 200
    s = src.json()
    assert s["source"]["key"] == "free" and s["source"]["label"] == "DELAYED"
    assert [c["id"] for c in s["brokers"]] == ["angel"] and s["brokers"][0]["steps"]
    assert "feed" in s and "age_s" in s["feed"]


def test_api_keys_are_not_echoed_and_mode_validation(client, live_dir):
    r = client.post("/api/live/keys", json={"broker": "angel", "api_key": "SUPERSECRETKEY123", "client_code": "",
                                             "mpin": "", "totp_secret": ""})
    assert r.status_code == 400 and r.json()["error"]["code"] == "LIVE_KEYS"
    assert "SUPERSECRETKEY123" not in r.text
    assert "Fill in" in r.json()["error"]["message"]
    # nothing was saved
    assert not (live_dir / "settings.json").exists()

    r2 = client.post("/api/live/keys", json={"broker": "unknown", "api_key": "x", "client_code": "y", "mpin": "1",
                                              "totp_secret": "z"})
    assert r2.status_code == 400 and "Angel One" in r2.json()["error"]["message"]

    m = client.post("/api/live/mode", json={"mode": "not-a-mode"})
    assert m.status_code == 400 and m.json()["error"]["code"] == "LIVE_MODE"
    assert client.post("/api/live/mode", json={"mode": "free"}).status_code == 200

    f = client.post("/api/live/forget", json={})
    assert f.status_code == 200 and f.json()["ok"] is True
    assert client.post("/api/live/keys", json={}).status_code == 400


def test_api_live_requires_token(client):
    r = client.get("/api/live/snapshot", headers={"X-App-Token": "wrong"})
    assert r.status_code in (401, 403)


def test_live_web_assets_are_wired_as_home(live_dir):
    html = (ROOT / "app" / "web" / "index.html").read_text(encoding="utf-8")
    assert '/static/live.js' in html and html.index("/static/live.js") < html.index("/static/app.js")
    assert 'href="#/live"' in html and "No real orders" in html
    js = (ROOT / "app" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    nav = js[js.index("const NAV = [") : js.index("function renderNav")]
    assert '"live", "Live"' in nav and nav.index('"live"') < nav.index('"stocks"')
    assert 'location.hash || "#/live"' in js and "live: () => viewLive()" in js and "AstraLive.mount" in js
    live = (ROOT / "app" / "web" / "static" / "live.js").read_text(encoding="utf-8")
    for needle in ("Buy ideas", "Sell / avoid ideas", "Most traded now", "Sector strength", "F&amp;O stock board",
                   "buying / selling pressure (estimate)", "PRACTICE ONLY", "Replay", "/api/live/snapshot", "/api/live/chart"):
        assert needle.lower() in live.lower() or needle in live, needle
    assert "buyers" not in live.lower().replace("not a count of buyers", "").replace("buyers or sellers", "")
    css = (ROOT / "app" / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert ".lv .lv-idea" in css and "@media (max-width: 760px)" in css
    # no inline handlers or styles in the live screen (CSP has no unsafe-inline)
    assert "onclick=" not in live and "style=" not in live
