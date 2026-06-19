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
    inputs are degenerate — for covered-write cashflows this means the realized loss
    exceeds ~99.99% of equity (IRR < lo) or all cashflows share a sign.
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


def covered_write_cashflows(equity: float, loan: float, interest_rate: float,
                            dividends: list[tuple[dt.date, float]], reinvest_rate: float,
                            trade_settle: dt.date, exp_settle: dt.date,
                            proceeds: float) -> list[tuple[dt.date, float]]:
    """Dated cash flows for a leveraged covered write (per share).

    -equity at trade_settle (premium and borrowed amount are already netted into equity);
    +amount at each dividend ex-date; the reinvestment growth of each dividend credited at
    exit; +(proceeds - loan - accruedInterest) at exp_settle. At loan=0 the loan/interest
    terms vanish.
    """
    days = (exp_settle - trade_settle).days
    accrued_interest = loan * interest_rate * days / 365.0
    terminal = proceeds - loan - accrued_interest
    flows = [(trade_settle, -equity)]
    for ex_date, amount in dividends:
        if ex_date < trade_settle or ex_date > exp_settle:
            continue  # defensive: closed-low boundary intentionally differs from dividends.project_schedule's half-open (start, end]; calc passes an already-filtered schedule so this never trims a valid div
        flows.append((ex_date, amount))
        terminal += amount * ((1.0 + reinvest_rate) ** ((exp_settle - ex_date).days / 365.0) - 1.0)
    flows.append((exp_settle, terminal))
    return flows
