"""Idea engine for the Live screen: plain-word intraday ideas from the smart-money read.

The rules are new and untested: every idea is marked PRACTICE ONLY. An idea is a paper
plan, not an order and not advice. Nothing here can reach a broker.

Money rules:
  * rank by signal quality and reward-to-risk after costs;
  * show no idea when nothing qualifies;
  * no new entries late in the session; open ideas are told to close before square-off;
  * daily loss limit: once today's logged ideas lose that much, no new ideas show;
  * every idea shown is logged with its result.
"""

from __future__ import annotations

import json
import math
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

TICK = 0.05                     # NSE cash tick for most stocks (paise rounded to 5)
MAX_IDEAS = 5                   # up to 5 buy ideas and up to 5 sell/avoid ideas
MIN_QUALITY = 55.0              # signal quality out of 100 needed to show an idea
MIN_NET_RR = 1.5                # reward-to-risk after costs needed to show an idea
GROSS_RR = 2.0                  # target is 2 x risk before costs
COST_PCT = 0.10                 # round-trip intraday cost estimate, % of turnover (brokerage, STT, exchange, GST, stamp, slippage)
MAX_STOP_PCT = 1.5              # stop wider than this (% of entry) is too much for an intraday idea
MAX_TRIGGER_GAP_PCT = 0.6       # entry trigger must be within this % of the last price
MAX_SINGLE_CAP_PCT = 20.0       # one idea cannot use more than this % of capital (position value)
DAILY_LOSS_LIMIT_PCT = 2.0      # stop new ideas after this % of capital is lost in a day
NEW_ENTRY_CUTOFF_MIN = 330      # 14:45 IST: no new intraday entries from this minute (minutes after 09:15)
CLOSE_ALERT_MIN = 345           # 15:00 IST: tell the user to close open ideas soon
SQUARE_OFF_MIN = 360            # 15:15 IST: typical broker square-off time
STALE_FEED_SECONDS = 45         # live feed older than this hides new ideas

PRACTICE_NOTE = "PRACTICE ONLY: this rule is new and has not been tested with real trades."
TERMINAL = ("TARGET_HIT", "STOP_HIT", "EXPIRED", "CLOSED_AT_CLOSE")


def _up(px: float, tick: float = TICK) -> float:
    return round(math.ceil(round(px / tick, 6)) * tick, 2)


def _down(px: float, tick: float = TICK) -> float:
    return round(math.floor(round(px / tick, 6)) * tick, 2)


def net_reward_risk(entry: float, stop: float, target: float, side: str, cost_pct: float = COST_PCT) -> tuple[float, float, float, float]:
    """(net reward-to-risk, risk per share incl. costs, net reward per share, cost per share)."""
    c = entry * cost_pct / 100.0
    if side == "BUY":
        risk = (entry - stop) + c
        reward = (target - entry) - c
    else:
        risk = (stop - entry) + c
        reward = (entry - target) - c
    return (reward / risk if risk > 0 else 0.0), risk, reward, c


def _money(v: float) -> str:
    return f"{v:,.2f}"


def _evaluate(row: dict, side: str, nifty_pct: float, sector_pct: dict, risk_budget: float, max_value: float, cost_pct: float) -> dict | None:
    rd = row.get("read") or {}
    st = rd.get("struct")
    if not st or st.get("dir") != ("bull" if side == "BUY" else "bear"):
        return None
    ltp = float(row.get("ltp") or 0)
    if ltp <= 0:
        return None
    bars = row.get("bars") or []
    if not bars:
        return None
    vwap = rd.get("vwap")
    from_open = float(row.get("from_open") or 0)
    pct = float(row.get("pct") or 0)
    sector = row.get("sector") or "OTHERS"
    sec = float(sector_pct.get(sector, 0.0) or 0.0)
    press = row.get("press") or {}
    disp = float(row.get("disp") or 0.0)
    atr = float(rd.get("atr") or 0.0) or ltp * 0.003
    ob = rd.get("ob") or {}
    fvg = rd.get("fvg") or {}
    last_high, last_low = float(bars[-1][1]), float(bars[-1][2])
    risk_dist = max(atr, ltp * 0.002)
    q = 0
    reasons: list[str] = []

    if side == "BUY":
        if vwap:
            if ltp <= float(vwap):
                return None
        elif from_open <= 0:
            return None
        if press and press.get("buy", 50) < 45:
            return None
        entry = _up(max(ltp, last_high) + TICK)
        if entry > ltp * (1 + MAX_TRIGGER_GAP_PCT / 100.0):
            return None
        ob_ok = bool(ob) and ob.get("dir") == 1 and float(ob.get("lo", entry)) < entry and (entry - float(ob.get("lo", entry))) <= 1.6 * risk_dist
        stop_raw = min(entry - 0.3 * risk_dist, float(ob["lo"]) - TICK) if ob_ok else entry - risk_dist
        stop = _down(stop_raw)
        if stop >= entry:
            return None
        if (entry - stop) / entry * 100.0 > MAX_STOP_PCT:
            return None
        target = _up(entry + GROSS_RR * (entry - stop))
        q += 20 if st.get("today") else 10
        reasons.append("The 5-minute trend broke upward today" + (f" at {st['time']}" if st.get("time") else "") + ".")
        if vwap:
            q += 15
            reasons.append(f"Price is above VWAP (₹{vwap:g}), the average price paid today.")
        else:
            q += 8
            reasons.append("Price is above today's open.")
        if ob_ok:
            q += 15
            reasons.append(f"An order block (a support zone) sits at ₹{_money(float(ob['lo']))} to {_money(float(ob['hi']))}.")
        elif fvg and fvg.get("dir") == 1 and float(fvg.get("dist_pct") or 0) <= 0:
            q += 8
            reasons.append(f"A fair value gap (a price gap) sits below at ₹{_money(float(fvg['lo']))} to {_money(float(fvg['hi']))}.")
        if sec > 0:
            q += 10
            reasons.append(f"Its sector ({sector}) is up {sec:.2f}% today.")
            if sec > nifty_pct:
                q += 5
        if pct - nifty_pct > 0.25:
            q += 10
            reasons.append(f"It is stronger than Nifty today ({pct:+.2f}% vs Nifty {nifty_pct:+.2f}%).")
        if press and press.get("buy", 50) >= 55:
            q += 10
            reasons.append(f"About {press['buy']}% of today's volume came on rising bars: buying pressure (estimate).")
        if disp >= 0.5:
            q += 10
        elif disp >= 0.25:
            q += 5
        if disp >= 1.0:
            q += 5
            reasons.append(f"Strong move since the open ({from_open:+.2f}%).")
        instruction = (
            f"Buy only if the price crosses ₹{_money(entry)}. "
            f"Put a stop loss at ₹{_money(stop)} and a target at ₹{_money(target)}."
        )
    else:
        if vwap:
            if ltp >= float(vwap):
                return None
        elif from_open >= 0:
            return None
        if press and press.get("buy", 50) > 55:
            return None
        entry = _down(min(ltp, last_low) - TICK)
        if entry < ltp * (1 - MAX_TRIGGER_GAP_PCT / 100.0):
            return None
        ob_ok = bool(ob) and ob.get("dir") == -1 and float(ob.get("hi", entry)) > entry and (float(ob.get("hi", entry)) - entry) <= 1.6 * risk_dist
        stop_raw = max(entry + 0.3 * risk_dist, float(ob["hi"]) + TICK) if ob_ok else entry + risk_dist
        stop = _up(stop_raw)
        if stop <= entry:
            return None
        if (stop - entry) / entry * 100.0 > MAX_STOP_PCT:
            return None
        target = _down(entry - GROSS_RR * (stop - entry))
        q += 20 if st.get("today") else 10
        reasons.append("The 5-minute trend broke downward today" + (f" at {st['time']}" if st.get("time") else "") + ".")
        if vwap:
            q += 15
            reasons.append(f"Price is below VWAP (₹{vwap:g}), the average price paid today.")
        else:
            q += 8
            reasons.append("Price is below today's open.")
        if ob_ok:
            q += 15
            reasons.append(f"An order block (a supply zone) sits at ₹{_money(float(ob['lo']))} to {_money(float(ob['hi']))}.")
        elif fvg and fvg.get("dir") == -1 and float(fvg.get("dist_pct") or 0) >= 0:
            q += 8
            reasons.append(f"A fair value gap (a price gap) sits above at ₹{_money(float(fvg['lo']))} to {_money(float(fvg['hi']))}.")
        if sec < 0:
            q += 10
            reasons.append(f"Its sector ({sector}) is down {abs(sec):.2f}% today.")
            if sec < nifty_pct:
                q += 5
        if nifty_pct - pct > 0.25:
            q += 10
            reasons.append(f"It is weaker than Nifty today ({pct:+.2f}% vs Nifty {nifty_pct:+.2f}%).")
        if press and press.get("buy", 50) <= 45:
            q += 10
            reasons.append(f"About {100 - press['buy']}% of today's volume came on falling bars: selling pressure (estimate).")
        if disp <= -0.5:
            q += 10
        elif disp <= -0.25:
            q += 5
        if disp <= -1.0:
            q += 5
            reasons.append(f"Weak move since the open ({from_open:+.2f}%).")
        instruction = (
            f"Do not buy this stock today. It looks weak. If you short sell for practice, enter below ₹{_money(entry)} "
            f"with a stop loss at ₹{_money(stop)} and a target at ₹{_money(target)}."
        )

    net_rr, risk_ps, _reward_ps, cost_ps = net_reward_risk(entry, stop, target, side, cost_pct)
    if net_rr < MIN_NET_RR:
        return None
    risk_per_share = abs(entry - stop) + cost_ps
    qty = int(math.floor(risk_budget / risk_per_share)) if risk_per_share > 0 else 0
    qty = min(qty, int(math.floor(max_value / entry)))
    if qty < 1:
        return None
    quality = min(100.0, float(q))
    if quality < MIN_QUALITY:
        return None
    score = round(0.6 * quality + 40.0 * min(net_rr, 3.0) / 3.0, 2)
    risk_rs = round(qty * risk_per_share, 0)
    cost_rs = round(qty * cost_ps, 0)
    return {
        "id": f"{row['sym']}-{side}-{int(round(entry * 100))}",
        "sym": row["sym"],
        "name": row.get("name") or row["sym"],
        "sector": sector,
        "side": side,
        "ltp": round(ltp, 2),
        "pct": round(pct, 2),
        "entry": entry,
        "target": target,
        "stop": stop,
        "qty": qty,
        "position_value": round(qty * entry, 0),
        "risk_rs": risk_rs,
        "cost_rs": cost_rs,
        "reward_rs": round(qty * abs(target - entry), 0),
        "rr": round(abs(target - entry) / abs(entry - stop), 2),
        "net_rr": round(net_rr, 2),
        "cost_pct": cost_pct,
        "quality": round(quality, 0),
        "score": score,
        "reasons": reasons[:3],
        "instruction": instruction,
        "vwap": vwap,
        "atr": round(atr, 2),
        "practice_only": True,
    }


def build_ideas(
    stocks: list[dict],
    indices: dict | None = None,
    *,
    capital: float = 100000.0,
    risk_pct: float = 0.5,
    cost_pct: float = COST_PCT,
    single_cap_pct: float = MAX_SINGLE_CAP_PCT,
    allow_new: bool = True,
) -> dict[str, Any]:
    """Rank intraday ideas from one snapshot frame. Pure function: no I/O, no logging."""
    indices = indices or {}
    nifty = indices.get("NIFTY") or {}
    nifty_pct = float(nifty.get("pct") or 0.0)
    risk_budget = float(capital) * float(risk_pct) / 100.0
    max_value = float(capital) * float(single_cap_pct) / 100.0
    by_sec: dict[str, list[float]] = {}
    for r in stocks:
        if r.get("pct") is not None:
            by_sec.setdefault(r.get("sector") or "OTHERS", []).append(float(r["pct"]))
    sector_pct = {k: sum(v) / len(v) for k, v in by_sec.items() if v}
    buys: list[dict] = []
    sells: list[dict] = []
    ready = 0
    if allow_new:
        for r in stocks:
            if not r.get("read") or not r.get("ltp"):
                continue
            ready += 1
            side = "BUY" if ((r.get("read") or {}).get("struct") or {}).get("dir") == "bull" else "SELL"
            idea = _evaluate(r, side, nifty_pct, sector_pct, risk_budget, max_value, cost_pct)
            if idea:
                (buys if side == "BUY" else sells).append(idea)
    buys.sort(key=lambda i: (-i["score"], -i["net_rr"], i["sym"]))
    sells.sort(key=lambda i: (-i["score"], -i["net_rr"], i["sym"]))
    return {
        "buy": buys[:MAX_IDEAS],
        "sell": sells[:MAX_IDEAS],
        "considered": ready,
        "min_quality": MIN_QUALITY,
        "min_net_rr": MIN_NET_RR,
        "practice_only": True,
        "practice_note": PRACTICE_NOTE,
    }


def replay_status(idea: dict, ltp: float) -> str:
    """Card status in replay, from the frame's last price only (no history kept)."""
    if idea["side"] == "BUY":
        if ltp >= idea["target"]:
            return "TARGET_HIT"
        if ltp >= idea["entry"]:
            return "OPEN"
        if ltp <= idea["stop"]:
            return "BELOW_STOP"
        return "NEW"
    if ltp <= idea["target"]:
        return "TARGET_HIT"
    if ltp <= idea["entry"]:
        return "OPEN"
    if ltp >= idea["stop"]:
        return "ABOVE_STOP"
    return "NEW"


# ---------------------------------------------------------------- idea log (every idea and its result)
_FILE_LOCK = threading.RLock()


class IdeaLog:
    """Paper log of every idea shown on the Live screen, with its result in R (risk units) and rupees."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else None

    def _load(self) -> dict:
        if self.path is None:
            return {"ideas": []}
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("ideas"), list):
                return d
        except Exception:
            pass
        return {"ideas": []}

    def _save(self, d: dict) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(json.dumps(d, indent=1))
        os.replace(tmp, self.path)

    def entries(self, day: str | None = None, limit: int = 60) -> list[dict]:
        with _FILE_LOCK:
            rows = self._load()["ideas"]
        if day:
            rows = [r for r in rows if r.get("date") == day]
        return rows[-limit:][::-1]

    def record(self, ideas: list[dict], frame_rows: list[dict], day: str, hhmm: str, minute: int | None = None) -> list[dict]:
        """Log new ideas and update today's open ones with the latest prices. Returns today's entries (newest first)."""
        ltps = {r["sym"]: float(r["ltp"]) for r in frame_rows if r.get("ltp")}
        with _FILE_LOCK:
            d = self._load()
            rows = d["ideas"]
            today = [r for r in rows if r.get("date") == day]
            by_id = {r["id"]: r for r in today}
            for idea in ideas:
                if idea["id"] in by_id:
                    continue
                entry = {
                    **{k: idea[k] for k in ("id", "sym", "name", "sector", "side", "entry", "target", "stop", "qty", "risk_rs", "cost_rs",
                                            "net_rr", "quality", "score", "reasons")},
                    "date": day,
                    "time": hhmm,
                    "seen_ltp": idea["ltp"],
                    "status": "NEW",
                    "progress": "NEW",
                    "opened_at": None,
                    "closed_at": None,
                    "exit_price": None,
                    "result_r": None,
                    "result_rs": None,
                    "last_ltp": idea["ltp"],
                    "last_time": hhmm,
                    "practice_only": True,
                }
                rows.append(entry)
                by_id[entry["id"]] = entry
            for r in today:
                ltp = ltps.get(r["sym"])
                if ltp is None:
                    continue
                r["last_ltp"] = round(ltp, 2)
                r["last_time"] = hhmm
                if r["progress"] == "NEW":
                    crossed = ltp >= r["entry"] if r["side"] == "BUY" else ltp <= r["entry"]
                    if crossed:
                        r["progress"] = "OPEN"
                        r["opened_at"] = hhmm
                if r["progress"] == "OPEN":
                    hit = self._hit(r, ltp)
                    if hit:
                        r["progress"] = "CLOSED"
                        r["status"] = hit
                        r["closed_at"] = hhmm
                        self._settle(r, r["target"] if hit == "TARGET_HIT" else r["stop"])
            if len(rows) > 2000:
                rows = rows[-2000:]
            d["ideas"] = rows
            self._save(d)
            out = [r for r in rows if r.get("date") == day]
        return out[::-1]

    @staticmethod
    def _hit(r: dict, ltp: float) -> str | None:
        if r["side"] == "BUY":
            if ltp >= r["target"]:
                return "TARGET_HIT"
            if ltp <= r["stop"]:
                return "STOP_HIT"
        else:
            if ltp <= r["target"]:
                return "TARGET_HIT"
            if ltp >= r["stop"]:
                return "STOP_HIT"
        return None

    @staticmethod
    def _settle(r: dict, exit_price: float) -> None:
        dist = abs(r["entry"] - r["stop"])
        gross_r = (exit_price - r["entry"]) / dist if r["side"] == "BUY" else (r["entry"] - exit_price) / dist
        c = r["entry"] * COST_PCT / 100.0
        result_r = (gross_r * dist - c) / (dist + c)       # R after round-trip costs
        r["exit_price"] = exit_price
        r["result_r"] = round(result_r, 2)
        r["result_rs"] = round(result_r * (r["risk_rs"] or 0), 0)

    def close_session(self, day: str, frame_rows: list[dict], hhmm: str = "15:30") -> list[dict]:
        """After the close: untriggered ideas expire; open ideas close at the last price."""
        ltps = {r["sym"]: float(r["ltp"]) for r in frame_rows if r.get("ltp")}
        with _FILE_LOCK:
            d = self._load()
            changed = False
            for r in d["ideas"]:
                if r.get("date") != day or r["progress"] in ("CLOSED",):
                    continue
                if r["progress"] == "NEW":
                    r["progress"] = "CLOSED"
                    r["status"] = "EXPIRED"
                    r["closed_at"] = hhmm
                    r["result_r"] = 0.0
                    r["result_rs"] = 0.0
                    changed = True
                elif r["progress"] == "OPEN":
                    ltp = ltps.get(r["sym"], r.get("last_ltp"))
                    if ltp is None:
                        continue
                    r["progress"] = "CLOSED"
                    r["status"] = "CLOSED_AT_CLOSE"
                    r["closed_at"] = hhmm
                    self._settle(r, float(ltp))
                    changed = True
            if changed:
                self._save(d)
            return [r for r in d["ideas"] if r.get("date") == day][::-1]

    @staticmethod
    def day_summary(entries: list[dict], frame_rows: list[dict]) -> dict:
        """Today's paper result in rupees: closed results plus open ideas marked to the last price."""
        ltps = {r["sym"]: float(r["ltp"]) for r in frame_rows if r.get("ltp")}
        realised = sum(float(r.get("result_rs") or 0) for r in entries if r["progress"] == "CLOSED")
        unrealised = 0.0
        for r in entries:
            if r["progress"] != "OPEN":
                continue
            ltp = ltps.get(r["sym"], r.get("last_ltp"))
            if ltp is None:
                continue
            sign = 1 if r["side"] == "BUY" else -1
            unrealised += sign * (float(ltp) - r["entry"]) * r["qty"]
        open_rows = [r for r in entries if r["progress"] == "OPEN"]
        return {
            "shown": len(entries),
            "open": len(open_rows),
            "closed": sum(1 for r in entries if r["progress"] == "CLOSED"),
            "wins": sum(1 for r in entries if (r.get("result_r") or 0) > 0),
            "losses": sum(1 for r in entries if (r.get("result_r") or 0) < 0),
            "realised_rs": round(realised, 0),
            "unrealised_rs": round(unrealised, 0),
            "day_rs": round(realised + unrealised, 0),
            "open_ideas": open_rows,
        }


def annotate(ideas: list[dict], entries: list[dict], ltps: dict[str, float], *, live: bool = True) -> list[dict]:
    """Add the current card status to each idea from today's log entries (live) or from the frame price (replay)."""
    by_id = {r["id"]: r for r in entries}
    out = []
    for idea in ideas:
        it = dict(idea)
        e = by_id.get(idea["id"])
        if live:
            if e:
                it["status"] = e["status"] if e["progress"] == "CLOSED" else e["progress"]
                it["result_r"] = e.get("result_r")
                it["result_rs"] = e.get("result_rs")
            else:
                it["status"] = "NEW"
        else:
            ltp = ltps.get(idea["sym"], idea["ltp"])
            it["status"] = replay_status(idea, float(ltp))
        out.append(it)
    return out


def now_hhmm() -> str:
    return datetime.now().strftime("%H:%M")
