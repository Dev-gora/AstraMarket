"""Live prices: the free public feed by default, or your own Angel One market-data login.

Ported from Market Lab (MIT License, Copyright (c) 2026 Market Lab contributors), lab/prices.py.
See LICENSE_market-lab.txt. AstraMarket changes: Angel One only, no daily-login brokers,
keys live in the app data folder (never in git), and the text names AstraMarket.

Keys are saved only on this computer, in <data folder>/live/settings.json. They are sent
to one place only: Angel One's own servers. They are never printed, logged, or sent back
to the page. Market data only: nothing here places, changes or cancels an order.
"""

from __future__ import annotations

import json
import os
import threading
import time

try:
    import websocket  # websocket-client
except ImportError:
    websocket = None

from . import brokers as B
from . import market as M

STATUS = {"state": "free", "since": None, "ticks": 0, "error": None, "subscribed": 0, "login": None}
HUB: dict[str, dict] = {}     # symbol -> {"ltp", "open", "high", "low", "prev", "vol", "t", "seq"}
MIN: dict[str, dict[int, float]] = {}   # symbol -> {minute_start_epoch: last price in that minute}
_MIN_DAY = {"d": None}
_SESSION: dict = {}
_LOCK = threading.Lock()
_SAVE = threading.RLock()
_WAKE = threading.Event()
_CUR = {"feed": None}


def _settings_path():
    return M.data_dir() / "settings.json"


def _read() -> dict:
    try:
        d = json.loads(_settings_path().read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}


def _write(d: dict) -> None:
    p = _settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1))
    os.replace(tmp, p)


def _keys(bid: str = "angel", d: dict | None = None) -> dict[str, str]:
    a = (d if d is not None else _read()).get(bid)
    a = a if isinstance(a, dict) else {}
    return {f["key"]: str(a.get(f["key"], "")).strip() for f in B.ANGEL.fields}


def saved(bid: str = "angel", d: dict | None = None) -> bool:
    return bid in B.ALL and all(_keys(bid, d).values())


def mode() -> str:
    d = _read()
    m = d.get("mode")
    if m == "free" or m in B.ALL:
        return m
    return "angel" if saved("angel", d) else "free"


def enabled() -> bool:
    m = mode()
    return m != "free" and saved(m)


def _clean(msg, bid: str | None = None) -> str:
    """An error sentence with every saved key blotted out, in case a broker repeats one back."""
    msg = str(msg)[:400]
    vals = [v for v in (_keys(bid).values() if bid in B.ALL else []) if len(v) >= 4]
    vals += [str(v) for v in (_SESSION.get("s") or {}).values() if len(str(v)) >= 4]
    for v in vals:
        msg = msg.replace(v, "•••")
    return msg[:200]


def public_status() -> dict:
    """The mode and the feed state. Never a key, not even part of one."""
    d, m = _read(), mode()
    b = B.ALL.get(m)
    return {
        "mode": m,
        "name": b.name if b else None,
        "speed": b.speed if b else None,
        "has_keys": saved(m, d) if b else False,
        "saved": [i for i in B.ALL if saved(i, d)],
        "state": STATUS["state"],
        "error": STATUS["error"],
        "subscribed": STATUS["subscribed"],
        "ticks": STATUS["ticks"],
        "since": STATUS["since"],
        "library": websocket is not None,
    }


def cards() -> list[dict]:
    return [b.card() for b in B.ALL.values()]


def _day() -> str:
    return str(M.now_ist().date())


def _session(bid: str):
    if _SESSION.get("broker") == bid and _SESSION.get("day") == _day():
        return _SESSION["s"]
    return None


def _keep(bid: str, s: dict) -> None:
    _SESSION.clear()
    _SESSION.update(broker=bid, day=_day(), s=s)
    STATUS["login"] = int(time.time())


def _drop() -> None:
    _SESSION.clear()


def set_mode(m: str) -> None:
    if m != "free":
        if m not in B.ALL:
            raise ValueError("Choose the free feed or Angel One.")
        if not saved(m):
            raise ValueError(f"Save your {B.ALL[m].name} keys first.")
    with _SAVE:
        d = _read()
        d["mode"] = m
        _write(d)
    restart()


def save_keys(body: dict) -> dict:
    """Check the keys with a real login first; save them only if Angel One accepts them."""
    bid = str(body.get("broker") or "angel")
    if bid not in B.ALL:
        raise ValueError("Only Angel One is supported for live ticks.")
    b = B.ALL[bid]
    keys = {f["key"]: str(body.get(f["key"], "")).strip() for f in b.fields}
    missing = [f["label"] for f in b.fields if not keys[f["key"]]]
    if missing:
        raise ValueError("Fill in every box: " + ", ".join(missing))
    if websocket is None:
        raise ValueError("The websocket library is missing. Run: python -m pip install websocket-client")
    try:
        s = b.login(keys)
    except ValueError as e:
        msg = str(e)
        for v in keys.values():
            msg = msg.replace(v, "•••") if len(v) >= 4 else msg
        raise ValueError(msg) from None
    with _SAVE:
        d = _read()
        d[bid] = keys
        d["mode"] = bid
        _write(d)
    restart(bid, s)
    return {"ok": True, **public_status()}


def forget_keys(bid: str | None = None) -> None:
    """Delete saved broker keys from this computer."""
    with _SAVE:
        d = _read()
        for i in ([bid] if bid in B.ALL else list(B.ALL)):
            d.pop(i, None)
            if d.get("mode") == i:
                d["mode"] = "free"
        if d.get("mode") not in B.ALL:
            d["mode"] = "free"
        _write(d)
    restart()


# ----------------------------------------------------------------------------- ticks in
def _store(sym: str, k: dict) -> None:
    """Take one tick. `t` is the exchange's time when the broker sends it."""
    k = {a: v for a, v in k.items() if v or a == "ltp"}
    if "ltp" in k and not k["ltp"]:
        k.pop("ltp")
    if not k:
        return
    now = time.time()
    with _LOCK:
        _new_day()
        cur = HUB.get(sym)
        timed = "t" in k
        moved = timed or (cur is not None and any(cur.get(a) != k[a] for a in ("ltp", "vol") if a in k and cur.get(a)))
        if cur is not None and not timed and all(cur.get(a) == v for a, v in k.items()):
            return
        cur = dict(cur or {})
        cur.update(k)
        if not timed and moved:
            cur["t"] = now
        cur["seq"] = STATUS["ticks"]
        cur.setdefault("ltp", None)
        HUB[sym] = cur
        if moved and k.get("ltp") and abs(now - cur.get("t", 0)) < 300:
            ist = M.now_ist()
            if _MIN_DAY["d"] != ist.date():
                MIN.clear()
                _MIN_DAY["d"] = ist.date()
            if 555 <= ist.hour * 60 + ist.minute <= 930 and ist.weekday() < 5:
                MIN.setdefault(sym, {})[int(cur["t"]) // 60 * 60] = k["ltp"]
        STATUS["ticks"] += 1


def _open_hours() -> bool:
    n = M.now_ist()
    return n.weekday() < 5 and 8 * 60 + 55 <= n.hour * 60 + n.minute <= 15 * 60 + 45


class Feed:
    """Angel One websocket: one connection, every tick pushed by the broker."""

    def __init__(self, bid: str, symbols, log=print):  # type: ignore[no-untyped-def]
        self.b, self.keys, self.log = B.ALL[bid], _keys(bid), log
        self.names = self.b.wire(symbols)
        self.ws, self.off, self.fail, self.got = None, threading.Event(), None, 0

    def close(self) -> None:
        self.off.set()
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass

    def _live(self) -> None:
        STATUS.update(state="live", since=int(time.time()), error=None, subscribed=len(self.names))
        self.log(f"live ticks: {self.b.name}, {len(self.names)} symbols")

    def run(self, s: dict) -> None:
        b, back = self.b, {v: x for x, v in self.names.items()}
        url, headers = b.ws(self.keys, s)

        def pinger(ws):  # type: ignore[no-untyped-def]
            while not self.off.wait(b.ping[0]):
                try:
                    ws.send(b.ping[1])
                except Exception:
                    return

        def on_open(ws):  # type: ignore[no-untyped-def]
            b.subscribe(ws, self.names)
            self._live()
            if b.ping:
                threading.Thread(target=pinger, args=(ws,), daemon=True).start()

        def on_message(ws, msg):  # type: ignore[no-untyped-def]
            if self.off.is_set():
                return
            try:
                ticks = b.parse(msg)
            except B.Refused as e:
                self.fail = e
                ws.close()
                return
            except Exception:
                return
            for name, k in ticks:
                sym = back.get(name)
                if sym:
                    self.got += 1
                    _store(sym, k)

        def on_error(ws, e):  # type: ignore[no-untyped-def]
            code = getattr(e, "status_code", None)
            if code in (400, 401, 403) and not self.fail:
                self.fail = B.Refused(f"{b.name} did not accept the connection (HTTP {code}). Either today's login has ended, or this account has no live-data plan.")
            elif not self.fail:
                self.fail = ValueError(f"Connection to {b.name} lost: {str(e)[:120]}")

        def watchdog(ws):  # type: ignore[no-untyped-def]
            seen = self.got
            while not self.off.wait(60):
                if _open_hours() and self.got == seen:
                    self.log(f"live ticks: {b.name} sent nothing for a minute, reconnecting")
                    try:
                        ws.close()
                    except Exception:
                        pass
                    return
                seen = self.got

        self.ws = websocket.WebSocketApp(url, header=headers, on_open=on_open, on_message=on_message, on_error=on_error)
        threading.Thread(target=watchdog, args=(self.ws,), daemon=True).start()
        self.ws.run_forever(ping_interval=20, ping_timeout=10)
        if self.off.is_set():
            return
        if isinstance(self.fail, B.Refused) or not self.got:
            raise self.fail or B.Refused(f"{b.name} closed the connection without sending a price.")
        STATUS["state"] = "reconnecting"


# ----------------------------------------------------------------------------- the loop
if websocket is not None:
    websocket.setdefaulttimeout(30)


def _clear() -> None:
    with _LOCK:
        HUB.clear()
        MIN.clear()
    STATUS.update(since=None, subscribed=0)


def restart(bid: str | None = None, s: dict | None = None) -> None:
    """Apply a new choice at once: drop the current connection; the loop picks up the new mode and keys."""
    _SESSION.clear()
    if s is not None and bid:
        _keep(bid, s)
    f = _CUR.get("feed")
    if f:
        f.close()
    _clear()
    STATUS["state"] = "connecting" if enabled() else "free"
    _WAKE.set()


def run(symbols_fn, log=print) -> None:  # type: ignore[no-untyped-def]
    """Keep the Angel One feed up: log in each day, reconnect with growing pauses. In free mode it just waits."""
    wait = 2
    while True:
        _WAKE.clear()
        bid = mode()
        if bid == "free" or not saved(bid):
            if HUB:
                _clear()
            STATUS["state"] = "free"
            _WAKE.wait(5)
            wait = 2
            continue
        b = B.ALL[bid]
        if websocket is None:
            STATUS["state"] = "library missing"
            _WAKE.wait(5)
            continue
        try:
            s = _session(bid)
            if s is None:
                STATUS["state"] = "connecting"
                s = b.login(_keys(bid))
                if mode() != bid:
                    continue
                _keep(bid, s)
            if STATUS["state"] != "reconnecting":
                STATUS["state"] = "connecting"
            f = _CUR["feed"] = Feed(bid, symbols_fn(), log)
            if mode() != bid:
                continue
            f.run(s)
            wait = 2
        except B.Refused as e:
            if mode() == bid and not _WAKE.is_set():
                msg = _clean(e, bid)
                STATUS.update(state="error", error=msg)
                log(f"live ticks: {msg}")
                _drop()
                wait = max(wait, 60)
        except Exception as e:
            if mode() == bid and not _WAKE.is_set():
                msg = _clean(e, bid)
                STATUS.update(state="error", error=msg)
                log(f"live ticks: {msg}")
        finally:
            _CUR["feed"] = None
        if _WAKE.wait(wait):
            wait = 2
            continue
        wait = min(wait * 2, 1800)


# ----------------------------------------------------------------------------- prices out
def _new_day() -> None:
    """At the first look on a new day, yesterday's ticks and minute closes are dropped."""
    d = M.now_ist().date()
    if _MIN_DAY["d"] != d:
        HUB.clear()
        MIN.clear()
        _MIN_DAY["d"] = d


def minute_closes(sym: str) -> dict[int, float]:
    """Today's 1-minute closes for `sym` built from live ticks: {minute_epoch: close}, or {}."""
    with _LOCK:
        _new_day()
        return dict(MIN.get(sym) or {})


def snapshot(since: int = -1) -> dict[str, dict]:
    """Ticks changed after sequence number `since` (all of them when since < 0)."""
    with _LOCK:
        _new_day()
        return {s: dict(v) for s, v in HUB.items() if v.get("ltp") and (since < 0 or v.get("seq", 0) > since)}
