"""Project a stock's dividend schedule into a holding window.

Pure, network-free. The reinvest rate is NOT applied here (reinvestment lives in
finance.covered_write_cashflows); this module only enumerates dated dividend principals.
"""
from __future__ import annotations

import calendar
import datetime as dt


def _add_months(d: dt.date, n: int) -> dt.date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


_MAX_SCHEDULE_STEPS = 64  # hard ceiling; <=24 payments in a 2-yr window at monthly step


def project_schedule(next_ex_date: dt.date | None, per_payment: float, frequency: int,
                     window_start: dt.date, window_end: dt.date) -> list[tuple[dt.date, float]]:
    """Forward-only ex-date schedule within the half-open window (window_start, window_end].

    Steps forward by 12/frequency months from next_ex_date. Forward-only is complete because
    next_ex_date is the next ex-date at/after today and window_start = trade_settle >= today.
    """
    if next_ex_date is None or not per_payment or per_payment <= 0 or not frequency or frequency <= 0:
        return []
    step = max(1, round(12 / frequency))
    out = []
    d = next_ex_date
    for _ in range(_MAX_SCHEDULE_STEPS):  # guard against runaway loops
        if d > window_end:
            break
        if window_start < d <= window_end:
            out.append((d, float(per_payment)))
        d = _add_months(d, step)
    return out


def raw_total(schedule) -> float:
    """Sum of dividend principals actually received in the window."""
    return sum(a for _, a in schedule)
