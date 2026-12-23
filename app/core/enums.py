"""Canonical enums. Labels v2 are the only user-facing action labels."""

from __future__ import annotations

from enum import Enum


class Label(str, Enum):
    BUY = "BUY"
    BUY_MORE = "BUY MORE"
    HOLD = "HOLD"
    PARTIAL_SELL = "PARTIAL SELL"
    SELL = "SELL"
    WATCHLIST = "WATCHLIST"
    IGNORE = "IGNORE"
    NO_TRADE = "NO TRADE"


SYSTEM_STATES = ("DATA_STALE", "INSUFFICIENT_DATA", "DATA_UNAVAILABLE")
ALL_LABELS = [label.value for label in Label] + list(SYSTEM_STATES)

OLD_LABEL_MAP = {
    "STRONG_BUY": Label.BUY.value,
    "STRONG_SELL": Label.SELL.value,
    "REDUCE": Label.PARTIAL_SELL.value,
    "AVOID": Label.IGNORE.value,
}


class Market(str, Enum):
    IN_STOCK = "IN_STOCK"
    IN_INDEX = "IN_INDEX"
    CRYPTO = "CRYPTO"


class Conviction(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Urgency(str, Enum):
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class Horizon(str, Enum):
    SWING = "SWING"
    MEDIUM = "MEDIUM"
    SHORT = "SHORT"
    LONG = "LONG"


HORIZON_DEFAULTS = {
    "IN_STOCK": {"SWING": 10, "MEDIUM": 40},
    "CRYPTO": {"SHORT": 5, "MEDIUM": 14, "LONG": 45},
}
