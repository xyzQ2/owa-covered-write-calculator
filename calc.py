"""Pure, network-free covered-write return math for the OWA calculator.

This is a WRITE calculator: the user sells the option, so the premium received
is the bid (with fallbacks). All functions here are deterministic and take plain
numbers / a DataFrame — no I/O.
"""
from __future__ import annotations

import math


def _num(x) -> float:
    """Coerce to float, treating None/blank as NaN."""
    if x is None:
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def write_price(bid, ask, mark, last) -> float:
    """Premium received when writing: bid if > 0, else mark, else last, else NaN.

    ``ask`` is accepted for signature symmetry but unused (you receive the bid
    when selling).
    """
    b, m, l = _num(bid), _num(mark), _num(last)
    if b > 0:
        return b
    if m > 0:
        return m
    if l > 0:
        return l
    return math.nan


def _intrinsic(spot: float, strike: float, side: str) -> float:
    if side == "call":
        return max(0.0, spot - strike)
    return max(0.0, strike - spot)


def time_value(price: float, spot: float, strike: float, side: str) -> float:
    """Option time value = price - intrinsic value, by side."""
    return _num(price) - _intrinsic(_num(spot), _num(strike), side)


def annualize(simple: float, days: int, compound: bool) -> float:
    """Annualize a simple-period return.

    days is guarded to >= 1 to avoid divide-by-zero. Compound uses
    (1 + r)^A - 1 only when 1 + r > 0; otherwise falls back to simple annual.
    """
    r = _num(simple)
    a = 365.0 / max(int(days), 1)
    if compound and (1.0 + r) > 0:
        return (1.0 + r) ** a - 1.0
    return r * a
