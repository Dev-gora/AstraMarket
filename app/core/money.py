"""Exact decimal money helpers. Floats are never used for money math."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

TWO = Decimal("0.01")
ZERO = Decimal("0")


class MoneyError(ValueError):
    """Raised when a value cannot be used as exact money."""


def D(value: Decimal | int | str) -> Decimal:
    """Convert an int or string to Decimal. Floats are rejected to prevent rounding drift."""
    if isinstance(value, bool):
        raise MoneyError("Boolean is not a money value")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        try:
            d = Decimal(value.strip())
        except (InvalidOperation, ValueError) as exc:
            raise MoneyError(f"Not a decimal value: {value!r}") from exc
        if not d.is_finite():
            raise MoneyError(f"Not a finite decimal value: {value!r}")
        return d
    raise MoneyError(f"Floats are not allowed for money math: {value!r}")


def round2(value: Decimal) -> Decimal:
    """Round to paise/cents, half up."""
    return value.quantize(TWO, rounding=ROUND_HALF_UP)


def fmt2(value: Decimal) -> str:
    """Stable two-decimal string for storage and display."""
    return str(round2(value))


def floor_to_step(value: Decimal, step: Decimal) -> Decimal:
    """Round down to the nearest quantity step."""
    if step <= 0:
        raise MoneyError("Step must be positive")
    return ((value / step).to_integral_value(rounding=ROUND_FLOOR)) * step


def floor_to_tick(price: Decimal, tick: Decimal) -> Decimal:
    """Round a price down to the tick size (conservative for stops and targets)."""
    if tick <= 0:
        raise MoneyError("Tick must be positive")
    return ((price / tick).to_integral_value(rounding=ROUND_FLOOR)) * tick


def ceil_to_tick(price: Decimal, tick: Decimal) -> Decimal:
    """Round a price up to the tick size (conservative for buy fills)."""
    if tick <= 0:
        raise MoneyError("Tick must be positive")
    return ((price / tick).to_integral_value(rounding=ROUND_CEILING)) * tick


def pct_of(value: Decimal, pct: Decimal) -> Decimal:
    return value * pct / Decimal(100)
