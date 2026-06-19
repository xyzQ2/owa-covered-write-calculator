"""Time-value engine: XIRR solver + leveraged covered-write cash-flow builder.

Pure and network-free. Option/domain semantics live in calc.py; this module only
knows about dated cash flows.
"""
from __future__ import annotations

import datetime as dt
import math


def xirr(cashflows: list[tuple[dt.date, float]],
         lo: float = -0.9999, hi: float = 100.0,
         tol: float = 1e-7, max_iter: int = 200) -> float:
    """Annualized IRR solving sum(cf / (1+r)^(days/365)) = 0 via bisection.

    Returns NaN if there is no sign change over [lo, hi] (no bracketed root) or the
    inputs are degenerate.
    """
    if not cashflows:
        return math.nan
    t0 = min(d for d, _ in cashflows)

    def npv(r: float) -> float:
        return sum(cf / ((1.0 + r) ** ((d - t0).days / 365.0)) for d, cf in cashflows)

    f_lo, f_hi = npv(lo), npv(hi)
    if math.isnan(f_lo) or math.isnan(f_hi) or f_lo * f_hi > 0:
        return math.nan
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol:
            return mid
        if f_lo * f_mid < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0
