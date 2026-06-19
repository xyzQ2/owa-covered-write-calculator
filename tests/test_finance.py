import math
import datetime as dt
import finance


def test_xirr_two_flows_matches_compound_annualized():
    # -100 today, +110 in exactly one year -> 10%/yr
    cfs = [(dt.date(2026, 1, 1), -100.0), (dt.date(2027, 1, 1), 110.0)]
    assert abs(finance.xirr(cfs) - 0.10) < 1e-4


def test_xirr_subyear_horizon():
    # -100 -> +105 over 96 days; (1+r)^(96/365)=1.05 -> r = 1.05^(365/96)-1
    cfs = [(dt.date(2026, 6, 17), -100.0), (dt.date(2026, 9, 21), 105.0)]
    expected = (1.05) ** (365 / 96) - 1
    assert abs(finance.xirr(cfs) - expected) < 1e-4


def test_xirr_no_sign_change_returns_nan():
    cfs = [(dt.date(2026, 1, 1), -100.0), (dt.date(2027, 1, 1), -5.0)]
    assert math.isnan(finance.xirr(cfs))


def test_xirr_deeply_negative_still_solves():
    # large loss but a real sign change -> finite negative IRR (bisection lower bound holds)
    cfs = [(dt.date(2026, 1, 1), -100.0), (dt.date(2026, 7, 1), 10.0)]
    r = finance.xirr(cfs)
    assert not math.isnan(r) and r < 0
