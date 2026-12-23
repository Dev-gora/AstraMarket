"""Core immutable data objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from .money import D


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    """UTC ISO-8601 with Z suffix and millisecond precision."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_iso(text: str) -> datetime:
    t = text.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DataValidationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Candle:
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    source: str = "UNKNOWN"
    is_final: bool = True

    def __post_init__(self) -> None:
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not isinstance(value, Decimal):
                raise DataValidationError("BAD_TYPE", f"{name} must be Decimal")
            if value <= 0:
                raise DataValidationError("BAD_PRICE", f"{name} must be positive")
        if not isinstance(self.volume, Decimal):
            raise DataValidationError("BAD_TYPE", "volume must be Decimal")
        if self.volume < 0:
            raise DataValidationError("BAD_VOLUME", "volume must not be negative")
        if self.high < self.low:
            raise DataValidationError("HIGH_BELOW_LOW", "high is below low")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise DataValidationError("OHLC_INCONSISTENT", "open/close outside high-low range")

    @property
    def close_time(self) -> datetime:
        return self.open_time

    def to_dict(self) -> dict[str, str]:
        return {
            "open_time": iso(self.open_time),
            "open": str(self.open),
            "high": str(self.high),
            "low": str(self.low),
            "close": str(self.close),
            "volume": str(self.volume),
            "source": self.source,
        }


@dataclass(frozen=True)
class Instrument:
    id: str
    market: str
    exchange: str
    symbol: str
    name: str
    currency: str
    timezone: str = "Asia/Kolkata"
    status: str = "ACTIVE"
    tick_size: Decimal = Decimal("0.05")
    qty_step: Decimal = Decimal("1")
    min_qty: Decimal = Decimal("1")
    min_value: Decimal = Decimal("0")
    sector: str | None = None
    is_beginner_universe: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_crypto(self) -> bool:
        return self.market == "CRYPTO"


def d(value: str | int | Decimal) -> Decimal:
    return D(value)
