"""Broker login for live market prices: Angel One only for now.

Ported from Market Lab (MIT License, Copyright (c) 2026 Market Lab contributors), lab/brokers.py.
See LICENSE_market-lab.txt. AstraMarket changes: only the Angel One broker is kept here,
and the help text is rewritten for AstraMarket.

Market data only: nothing in this file can place, change or cancel an order. The login
gives a session token and a market-feed token; the feed only reads prices.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from . import market as M

UA = "AstraMarket/0.1"
NSE_INDEX_TOKENS = {"NIFTY": "26000", "BANKNIFTY": "26009", "FINNIFTY": "26037", "MIDCPNIFTY": "26074"}


class Refused(ValueError):
    """The broker said no to the login or the token: ask the user, do not hammer the broker."""


class NoData(Refused):
    """The login works but the account has no market-data access."""


def _message(body):  # type: ignore[no-untyped-def]
    """The human sentence inside a broker's error answer."""
    try:
        d = json.loads(body)
    except Exception:
        return ""
    stack = [d]
    while stack:
        x = stack.pop(0)
        if isinstance(x, dict):
            for k in ("message", "errorMessage", "emsg", "errMsg", "Message", "error_message", "remarks", "description"):
                if isinstance(x.get(k), str) and x[k].strip():
                    return x[k].strip()[:160]
            stack += [v for v in x.values() if isinstance(v, (dict, list))]
        elif isinstance(x, list):
            stack += x[:3]
    return ""


def call(who, url, headers=None, body=None, form=None, text=None, timeout=20):  # type: ignore[no-untyped-def]
    """One HTTPS request, JSON back. Raises Refused / ValueError with a sentence the user can act on."""
    h = {"Accept": "application/json", "User-Agent": UA, **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        h.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif text is not None:
        data = text.encode()
        h.setdefault("Content-Type", "text/plain")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        msg = _message(e.read() or b"") or f"HTTP {e.code}"
        if e.code in (400, 401, 403):
            raise Refused(f"{who} refused: {msg}")
        if e.code == 429:
            raise ValueError(f"{who} asked to slow down (too many requests). Trying again in a moment.")
        raise ValueError(f"{who} answered with an error: {msg}")
    except Exception as e:
        raise ValueError(f"Could not reach {who} ({type(e).__name__}). Check your internet connection.")
    try:
        return json.loads(raw)
    except Exception:
        raise ValueError(f"{who} sent an answer that could not be read. Try again in a minute.")


def totp(secret):  # type: ignore[no-untyped-def]
    sec = re.sub(r"[\s-]", "", secret).upper()
    try:
        key = base64.b32decode(sec + "=" * (-len(sec) % 8))
    except Exception:
        raise Refused("The TOTP secret is not valid. It is the long text key shown next to the QR code, not the 6-digit code.")
    h = hmac.new(key, struct.pack(">Q", int(time.time()) // 30), hashlib.sha1).digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000).zfill(6)


_NSE = {"t": 0, "d": {}}


def nse_list() -> dict[str, list[str]]:
    """NSE symbol -> [exchange token, ISIN], from a public instrument list. Cached on disk."""
    if _NSE["d"] and time.time() - _NSE["t"] < 12 * 3600:
        return _NSE["d"]
    folder = M.data_dir() / "brokers"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "nse.json"
    if not f.exists() or time.time() - f.stat().st_mtime > 20 * 3600:
        d = {}
        ua = {"User-Agent": UA}
        try:
            raw = urllib.request.urlopen(
                urllib.request.Request("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz", headers=ua), timeout=60
            ).read()
            for x in json.loads(gzip.decompress(raw)):
                if x.get("segment") == "NSE_EQ" and x.get("trading_symbol") and (
                    x.get("instrument_type") == "EQ" or x["trading_symbol"] not in d
                ):
                    d[x["trading_symbol"]] = [str(x["exchange_token"]), x.get("isin") or ""]
        except Exception:
            pass
        if len(d) > 1000:
            f.write_text(json.dumps(d), encoding="utf-8")
        elif not f.exists():
            raise ValueError("Could not download the NSE stock list. Check your internet connection.")
    _NSE.update(t=time.time(), d=json.loads(f.read_text(encoding="utf-8")))
    return _NSE["d"]


def chunks(seq, n):  # type: ignore[no-untyped-def]
    seq = list(seq)
    return [seq[i:i + n] for i in range(0, len(seq), n)]


def _smart_packet(b, off=0):  # type: ignore[no-untyped-def]
    """Angel One market-data packet: prices are in paise."""
    if len(b) < off + 51:
        return None
    tok = b[off + 2:off + 27].split(b"\x00", 1)[0].decode("ascii", "ignore")
    t_ms, ltp = struct.unpack_from("<qq", b, off + 35)
    k = {"ltp": ltp / 100, "t": t_ms / 1000}
    if b[off] >= 2 and len(b) >= off + 123:
        o, h, lo, c = struct.unpack_from("<qqqq", b, off + 91)
        k.update(vol=struct.unpack_from("<q", b, off + 67)[0], open=o / 100, high=h / 100, low=lo / 100, prev=c / 100)
    return tok, k


class Angel:
    """Angel One SmartAPI market data: login with client code, MPIN and TOTP, then one websocket."""

    id = "angel"
    name = "Angel One"
    site = "https://smartapi.angelone.in/"
    docs = "https://smartapi.angelone.in/docs"
    cost = "Free"
    speed = "Live ticks"
    kind = "ws"
    tested = False
    ready = ("Your Angel One client code", "Your 4-digit MPIN", "Your TOTP secret (the text key under the QR code)")
    fields = (
        {"key": "api_key", "label": "API key", "hint": "From My Apps on smartapi.angelone.in", "secret": True},
        {"key": "client_code", "label": "Client code", "hint": "Your Angel One login ID", "secret": False},
        {"key": "mpin", "label": "MPIN", "hint": "The 4-digit PIN you log in with", "secret": True},
        {"key": "totp_secret", "label": "TOTP secret", "hint": "The text key under the QR code, not the 6-digit code", "secret": True},
    )
    ping = (25, "ping")

    def card(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "site": self.site,
            "docs": self.docs,
            "cost": self.cost,
            "speed": self.speed,
            "ready": list(self.ready),
            "fields": [dict(f) for f in self.fields],
            "steps": [
                "Open smartapi.angelone.in and sign in with your Angel One client code.",
                "Create an app under My Apps to get an API key. Enable market data on the app.",
                "Turn on TOTP two-factor login in your Angel One profile and keep the text secret key.",
                "Type the API key, client code, MPIN and TOTP secret in the boxes above, then press Test and save keys.",
                "The app makes one login to check the keys, saves them in this computer's app data folder, and reads live prices only. It can never place an order.",
            ],
        }

    def login(self, k: dict) -> dict:
        h = {
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "127.0.0.1",
            "X-ClientPublicIP": "127.0.0.1",
            "X-MACAddress": "00:00:00:00:00:00",
            "X-PrivateKey": k["api_key"],
        }
        r = call(
            self.name,
            "https://apiconnect.angelone.in/rest/auth/angelbroking/user/v1/loginByPassword",
            h,
            body={"clientcode": k["client_code"], "password": k["mpin"], "totp": totp(k["totp_secret"])},
        )
        d = r.get("data") or {}
        if not r.get("status") or not d.get("feedToken"):
            raise Refused(f"Angel One refused the login: {r.get('message') or 'unknown reason'} {r.get('errorcode') or ''}".strip())
        return {"jwt": d["jwtToken"], "feed": d["feedToken"]}

    def wire(self, symbols) -> dict[str, str]:  # type: ignore[no-untyped-def]
        d = nse_list()
        ix = {"NIFTY": "99926000", "BANKNIFTY": "99926009", "FINNIFTY": "99926037", "MIDCPNIFTY": "99926074", "SENSEX": "99919000"}
        return {**ix, **{s: d[s][0] for s in symbols if s in d}}

    def ws(self, k, s):  # type: ignore[no-untyped-def]
        return (
            "wss://smartapisocket.angelone.in/smart-stream",
            [
                f"Authorization: Bearer {s['jwt']}",
                f"x-api-key: {k['api_key']}",
                f"x-client-code: {k['client_code']}",
                f"x-feed-token: {s['feed']}",
            ],
        )

    def subscribe(self, ws, w):  # type: ignore[no-untyped-def]
        bse = [t for s, t in w.items() if s == "SENSEX"]
        lst = [{"exchangeType": 1, "tokens": [t for s, t in w.items() if s != "SENSEX"]}] + ([{"exchangeType": 3, "tokens": bse}] if bse else [])
        ws.send(json.dumps({"correlationID": "astramarket01", "action": 1, "params": {"mode": 2, "tokenList": lst}}))

    def parse(self, msg):  # type: ignore[no-untyped-def]
        p = None if isinstance(msg, str) else _smart_packet(msg)
        return [p] if p else []


ANGEL = Angel()
ALL = {ANGEL.id: ANGEL}
