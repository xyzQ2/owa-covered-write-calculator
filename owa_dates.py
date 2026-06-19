"""T+1 settlement dates and holding-period day counts (US market holidays).

Pure, network-free. Used to annualize returns over the settle-to-settle window,
matching the Bloomberg 'N Days between Settlements' figure.
"""
from __future__ import annotations

import datetime as dt

import holidays

# NYSE market holiday calendar (covers the settlement window for US equities/options).
_CAL = holidays.NYSE()


def _next_business_day(d: dt.date) -> dt.date:
    nd = d + dt.timedelta(days=1)
    while nd.weekday() >= 5 or nd in _CAL:
        nd += dt.timedelta(days=1)
    return nd


def settlement_date(trade_date: dt.date) -> dt.date:
    """T+1 settlement: the next NYSE business day after the trade/expiration date."""
    return _next_business_day(trade_date)


def days_between_settlements(trade_date: dt.date, expiry_date: dt.date) -> int:
    """Calendar days between the two settlement dates (the annualization basis)."""
    return (settlement_date(expiry_date) - settlement_date(trade_date)).days
