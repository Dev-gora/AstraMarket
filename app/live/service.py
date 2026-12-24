"""Live screen service: feed lifecycle, snapshot payload with ideas, replay, charts and source keys.

Market data only. Nothing here can place, change or cancel a real order. Every idea is a
paper plan marked PRACTICE ONLY.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from typing import Any

from . import feed as F
from . import ideas as I
from . import market as M
from . import prices as AN
from . import replay as RP

_STARTED = {"done": False}
_TF = ("1m", "5m", "15m", "60m", "1d")


# ---------------------------------------------------------------- background engine
def start_background(log=print) -> None:  # type: ignore[no-untyped-def]
    """Start the public live feed and the optional broker tick loop (once per process)."""
    if _STARTED["done"]:
        return
    _STARTED["done"] = True
    threading.Thread(target=F.run, kwargs={"log": log}, daemon=True, name="astra-live-feed").start()
    threading.Thread(target=AN.run, args=(F.known_symbols,), kwargs={"log": log}, daemon=True, name="astra-live-ticks").start()


def _log_path():
    return M.data_dir() / "ideas.json"


def _jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, default=float))


def _hhmm(minute: int) -> str:
    t = 555 + max(0, min(375, int(minute)))
    return f"{t // 60:02d}:{t % 60:02d}"


def _hms(epoch: float | None) -> str | None:
    if not epoch:
        return None
    return datetime.fromtimestamp(float(epoch), tz=M.IST).strftime("%H:%M:%S")


def feed_health() -> dict[str, Any]:
    epoch = float(F.STATE.get("epoch") or 0)
    age = int(max(0.0, time.time() - epoch)) if epoch else None
    return {
        "age_s": age,
        "errors": int(F.STATE.get("errors") or 0),
        "running": bool(F.STATE.get("running")),
        "stocks": len(F.STATE.get("stocks") or {}),
        "slow": time.time() < float(F.STATE.get("slow_until") or 0),
    }


def _source() -> dict[str, Any]:
    ps = AN.public_status()
    broker = {k: ps.get(k) for k in ("mode", "name", "state", "error", "has_keys", "saved", "ticks", "subscribed", "library")}
    if ps.get("mode") != "free" and ps.get("state") == "live":
        return {
            "key": "angel",
            "label": "LIVE",
            "name": f"{ps.get('name') or 'Broker'} live ticks",
            "detail": "Live ticks from your own Angel One market-data login. Prices only: no orders can be placed.",
            "broker": broker,
        }
    detail = "Free public feed: prices are a few seconds behind NSE and update every 4 to 12 seconds."
    if ps.get("mode") not in (None, "free"):
        err = ps.get("error") or ps.get("state") or "not connected"
        detail = f"Angel One is not connected ({err}). Using the free public feed."
    return {"key": "free", "label": "DELAYED", "name": "Yahoo Finance + NSE public data", "detail": detail, "broker": broker}


def _capital(settings: dict, db: Any) -> dict[str, Any]:
    risk = settings.get("risk", {})
    try:
        capital = float(risk.get("capital_inr", 100000))
    except (TypeError, ValueError):
        capital = 100000.0
    source = "settings"
    try:
        row = db.query_one("SELECT available_cash_inr FROM user_profile WHERE id='main'")
        if row and row.get("available_cash_inr") not in (None, ""):
            v = float(row["available_cash_inr"])
            if v > 0:
                capital, source = v, "profile"
    except Exception:
        pass
    try:
        risk_pct = float(risk.get("risk_per_trade_pct", "0.5"))
    except (TypeError, ValueError):
        risk_pct = 1.0
    if risk_pct <= 0 or risk_pct > 2:
        risk_pct = 1.0
    try:
        single_cap = float(risk.get("single_stock_cap_pct", "20"))
    except (TypeError, ValueError):
        single_cap = 20.0
    return {
        "capital": round(capital, 0),
        "risk_pct": risk_pct,
        "risk_budget": round(capital * risk_pct / 100.0, 0),
        "single_cap_pct": single_cap,
        "daily_loss_limit": round(capital * I.DAILY_LOSS_LIMIT_PCT / 100.0, 0),
        "daily_loss_limit_pct": I.DAILY_LOSS_LIMIT_PCT,
        "source": source,
    }


def _compact(row: dict) -> dict[str, Any]:
    rd = row.get("read") or {}
    out = {k: row.get(k) for k in ("sym", "name", "sector", "ltp", "pct", "from_open", "disp", "value_cr", "vol", "vol_ratio", "press", "pdh", "pdl", "liq")}
    out["struct"] = rd.get("struct")
    out["vwap"] = rd.get("vwap")
    out["atr"] = rd.get("atr")
    out["has_read"] = bool(rd)
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in out.items()}


def _most_traded(rows: list[dict]) -> dict[str, Any]:
    live = [r for r in rows if r.get("ltp")]
    by_val = sorted([r for r in live if r.get("value_cr")], key=lambda r: -float(r["value_cr"]))[:8]
    by_vol = sorted([r for r in live if r.get("vol_ratio")], key=lambda r: -float(r["vol_ratio"]))[:8]
    item_keys = ("sym", "name", "sector", "ltp", "pct", "from_open", "value_cr", "vol", "vol_ratio", "press")
    return {
        "by_value": [{k: r.get(k) for k in item_keys} for r in by_val],
        "by_volume": [{k: r.get(k) for k in item_keys} for r in by_vol],
        "note": "Buying / selling pressure is an estimate: the share of today's volume that traded on rising 5-minute bars vs falling bars. It is not a count of buyers or sellers.",
    }


def _indices(indices: dict) -> dict[str, Any]:
    out = {}
    for k, v in (indices or {}).items():
        rd = v.get("read") or {}
        out[k] = {"ltp": v.get("ltp"), "pct": v.get("pct"), "from_open": v.get("from_open"), "expiry": v.get("expiry"), "delay": v.get("delay"),
                  "struct": rd.get("struct"), "vwap": rd.get("vwap")}
    return out


def _clean_entry(e: dict) -> dict[str, Any]:
    keys = ("id", "sym", "name", "sector", "side", "entry", "target", "stop", "qty", "risk_rs", "net_rr", "quality",
            "status", "progress", "opened_at", "closed_at", "exit_price", "result_r", "result_rs", "time", "last_ltp", "reasons")
    return {k: e.get(k) for k in keys}


def _late_reason(minute: int) -> str:
    base = "It is late in the session. No new intraday entries after 2:45 PM."
    if minute >= I.CLOSE_ALERT_MIN:
        return base + " Close any open intraday idea now: your broker can square it off from about 3:15 PM."
    return base + " Plan to close any open intraday idea before your broker's square-off at about 3:15 PM."


def build_view(frame: dict, *, settings: dict, db: Any, replay: dict | None = None) -> dict[str, Any]:
    """Turn one frame (live snapshot or replay frame) into the Live screen payload, with the money rules applied."""
    rows_all = list(frame.get("stocks") or [])
    indices = frame.get("indices") or {}
    sectors = sorted(frame.get("sectors") or [], key=lambda s: -(s.get("pct") or 0))
    cap = _capital(settings, db)
    now = M.now_ist()
    minute = (now.hour * 60 + now.minute) - 555
    day = now.date().isoformat()
    log = I.IdeaLog(_log_path())
    ltps = {r["sym"]: float(r["ltp"]) for r in rows_all if r.get("ltp")}
    log_payload: dict[str, Any] = {"today": [], "summary": None, "saved": False}
    alert = None

    if replay:
        minute_r = int(replay["minute"])
        label = f"Replaying saved 5-minute bars for {replay['date']} up to {_hhmm(minute_r)} IST. Cards update as the replay plays."
        status = {"market": "replay", "label": "REPLAY", "source": "Replay: saved 5-minute bars (Yahoo Finance)", "detail": label,
                  "time": frame.get("time"), "last_update": _hhmm(minute_r), "age_s": None, "errors": 0, "broker": None}
        hidden, reason = False, None
        if not rows_all:
            hidden, reason = True, "No saved bars for this session. Pick another date."
        elif minute_r >= I.NEW_ENTRY_CUTOFF_MIN:
            hidden, reason = True, _late_reason(minute_r)
        built = I.build_ideas(rows_all, indices, capital=cap["capital"], risk_pct=cap["risk_pct"], single_cap_pct=cap["single_cap_pct"],
                              allow_new=not hidden)
        buy = I.annotate(built["buy"], [], ltps, live=False) if not hidden else []
        sell = I.annotate(built["sell"], [], ltps, live=False) if not hidden else []
        open_ideas: list[dict] = []
        log_payload = {"today": [], "summary": None, "saved": False, "note": "Replay ideas are not saved to the idea log."}
    else:
        src = _source()
        market = M.market_status(now)
        health = feed_health()
        status = {
            "market": market,
            "label": src["label"],
            "source": src["name"],
            "detail": src["detail"],
            "time": frame.get("time"),
            "last_update": _hms(frame.get("epoch")),
            "age_s": health["age_s"],
            "errors": health["errors"],
            "broker": src["broker"],
        }
        # Always keep today's logged ideas up to date with the latest prices (no new ones added here).
        entries = log.record([], rows_all, day, now.strftime("%H:%M"), minute)
        summary = I.IdeaLog.day_summary(entries, rows_all)
        hidden, reason = False, None
        fresh = health["age_s"] is not None and health["age_s"] <= I.STALE_FEED_SECONDS and not health["slow"]
        if market == "closed" and minute > 375 and entries:
            entries = log.close_session(day, rows_all)
            summary = I.IdeaLog.day_summary(entries, rows_all)
        if not rows_all or not ltps:
            hidden, reason = True, "The live feed has no prices yet. It starts within about a minute after the app opens."
        elif market != "open":
            hidden, reason = True, "The market is closed. New intraday ideas show only while the market is open. Press Replay to see a past session."
        elif not fresh:
            if health["slow"]:
                why = "Yahoo asked the app to slow down."
            elif health["age_s"] is None:
                why = "the feed has not finished its first update yet."
            else:
                why = f"the last update was {health['age_s']} seconds ago."
            hidden, reason = True, f"The live feed is old or failed: {why} New ideas are hidden until fresh prices arrive."
        elif minute >= I.NEW_ENTRY_CUTOFF_MIN:
            hidden, reason = True, _late_reason(minute)
        elif summary["day_rs"] <= -cap["daily_loss_limit"]:
            hidden, reason = True, (
                f"Daily loss limit hit: today's ideas are down ₹{abs(summary['day_rs']):,.0f} "
                f"(limit ₹{cap['daily_loss_limit']:,.0f}, {I.DAILY_LOSS_LIMIT_PCT:g}% of capital). No new ideas today."
            )
        built = I.build_ideas(rows_all, indices, capital=cap["capital"], risk_pct=cap["risk_pct"], single_cap_pct=cap["single_cap_pct"],
                              allow_new=not hidden)
        if not hidden:
            entries = log.record(built["buy"] + built["sell"], rows_all, day, now.strftime("%H:%M"), minute)
            summary = I.IdeaLog.day_summary(entries, rows_all)
            buy = I.annotate(built["buy"], entries, ltps, live=True)
            sell = I.annotate(built["sell"], entries, ltps, live=True)
        else:
            buy, sell = [], []
        open_ideas = [_clean_entry(e) for e in entries if e.get("progress") == "OPEN"]
        open_ideas = [{**e, "instruction": "Close this idea before your broker's square-off at about 3:15 PM."} for e in open_ideas]
        if open_ideas and market == "open" and minute >= I.CLOSE_ALERT_MIN:
            alert = "It is after 3:00 PM. Close open intraday ideas now: your broker can square them off from about 3:15 PM."
        log_payload = {"today": [_clean_entry(e) for e in entries[:20]], "summary": summary, "saved": True}

    ideas_payload = {
        "buy": buy,
        "sell": sell,
        "hidden": hidden,
        "reason": reason,
        "considered": built["considered"],
        "min_quality": built["min_quality"],
        "min_net_rr": built["min_net_rr"],
        "practice_only": True,
        "practice_note": I.PRACTICE_NOTE,
        "open": open_ideas,
        "cutoff_min": I.NEW_ENTRY_CUTOFF_MIN,
        "square_off_min": I.SQUARE_OFF_MIN,
    }
    board = sorted((_compact(r) for r in rows_all if r.get("ltp")), key=lambda r: -(r.get("disp") or 0))
    payload = {
        "mode": "replay" if replay else "live",
        "status": status,
        "ideas": ideas_payload,
        "most_traded": _most_traded(rows_all),
        "board": board,
        "sectors": sectors,
        "indices": _indices(indices),
        "log": log_payload,
        "capital": cap,
        "alert": alert,
        "clock": {"ist": now.strftime("%H:%M:%S"), "minute": minute, "keep_open_hint": "Open intraday ideas should be closed before your broker's square-off at about 3:15 PM."},
        "volume_note": "Replay: value traded is estimated from 5-minute volume × price." if replay else None,
        "practice_only": True,
    }
    return _jsonable(payload)


# ---------------------------------------------------------------- endpoints
def snapshot(settings: dict, db: Any) -> dict[str, Any]:
    frame = F.snapshot(paths=False)
    return build_view(frame, settings=settings, db=db)


def replay_dates() -> dict[str, Any]:
    return {"dates": RP.dates()}


def replay_frame(date: str, minute: int, settings: dict, db: Any) -> dict[str, Any]:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date or ""):
        raise ValueError("That replay date is not valid.")
    minute = int(max(5, min(375, minute)))
    frame = RP.frame(date, minute)
    return build_view(frame, settings=settings, db=db, replay={"date": date, "minute": minute})


def chart(sym: str, tf: str = "5m", date: str | None = None, minute: int | None = None) -> dict[str, Any]:
    sym = (sym or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9&_\-^]{1,24}", sym):
        return {"error": "That stock symbol is not valid."}
    if date:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            return {"error": "That replay date is not valid."}
        return _jsonable(RP.chart(date, int(minute or 375), sym))
    if tf not in _TF:
        return {"error": "That timeframe is not available."}
    try:
        return _jsonable(F.chart(sym, tf))
    except Exception:
        return {"error": "Could not load the chart from Yahoo Finance right now. Check your internet connection."}


def source_status() -> dict[str, Any]:
    return {"source": _source(), "brokers": AN.cards(), "feed": feed_health()}


def save_keys(body: dict) -> dict[str, Any]:
    return AN.save_keys(body)


def set_mode(mode: str) -> dict[str, Any]:
    AN.set_mode(mode or "free")
    return {"ok": True, **AN.public_status()}


def forget_keys(broker: str | None = None) -> dict[str, Any]:
    AN.forget_keys(broker or None)
    return {"ok": True, **AN.public_status()}
