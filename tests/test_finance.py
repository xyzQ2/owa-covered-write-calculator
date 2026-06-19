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
    expected = (10 / 100) ** (365 / (dt.date(2026, 7, 1) - dt.date(2026, 1, 1)).days) - 1
    assert abs(r - expected) < 0.01


def test_covered_write_cashflows_unlevered_no_div():
    # m=100% -> loan=0; no dividends; -equity at t0, +proceeds at exit
    flows = finance.covered_write_cashflows(
        equity=193.19, loan=0.0, interest_rate=0.0734, dividends=[],
        reinvest_rate=0.0367, trade_settle=dt.date(2026, 6, 17),
        exp_settle=dt.date(2026, 9, 21), proceeds=195.0)
    assert flows[0] == (dt.date(2026, 6, 17), -193.19)
    # only two flows when no dividends and loan=0
    assert len(flows) == 2
    assert flows[-1][0] == dt.date(2026, 9, 21)
    assert abs(flows[-1][1] - 195.0) < 1e-9  # proceeds - 0 loan - 0 interest


def test_covered_write_cashflows_dividend_dated_plus_reinvest_growth():
    flows = finance.covered_write_cashflows(
        equity=193.19, loan=0.0, interest_rate=0.0, dividends=[(dt.date(2026, 8, 10), 1.69)],
        reinvest_rate=0.0367, trade_settle=dt.date(2026, 6, 17),
        exp_settle=dt.date(2026, 9, 21), proceeds=195.0)
    # dividend principal dated at ex-date
    assert (dt.date(2026, 8, 10), 1.69) in flows
    # terminal = proceeds + reinvest growth of the dividend to exit
    growth = 1.69 * ((1.0367) ** ((dt.date(2026, 9, 21) - dt.date(2026, 8, 10)).days / 365) - 1)
    terminal = [cf for d, cf in flows if d == dt.date(2026, 9, 21)][0]
    assert abs(terminal - (195.0 + growth)) < 1e-9


def test_covered_write_cashflows_dividend_after_exp_settle_is_ignored():
    # A dividend dated after exp_settle must be silently dropped.
    trade_settle = dt.date(2026, 6, 17)
    exp_settle = dt.date(2026, 9, 21)
    proceeds = 195.0
    late_div = dt.date(2026, 11, 10)  # after exp_settle
    flows = finance.covered_write_cashflows(
        equity=193.19, loan=0.0, interest_rate=0.0, dividends=[(late_div, 1.69)],
        reinvest_rate=0.0367, trade_settle=trade_settle,
        exp_settle=exp_settle, proceeds=proceeds)
    # terminal must equal proceeds (no reinvest growth added for the ignored dividend)
    terminal = [cf for d, cf in flows if d == exp_settle][0]
    assert abs(terminal - proceeds) < 1e-9
    # the late ex-date must not appear in flows
    assert late_div not in [d for d, _ in flows]


def test_covered_write_cashflows_dividend_before_trade_settle_is_ignored():
    # A dividend dated before trade_settle must be silently dropped.
    trade_settle = dt.date(2026, 6, 17)
    exp_settle = dt.date(2026, 9, 21)
    proceeds = 195.0
    early_div = dt.date(2026, 5, 10)  # before trade_settle
    flows = finance.covered_write_cashflows(
        equity=193.19, loan=0.0, interest_rate=0.0, dividends=[(early_div, 1.69)],
        reinvest_rate=0.0367, trade_settle=trade_settle,
        exp_settle=exp_settle, proceeds=proceeds)
    terminal = [cf for d, cf in flows if d == exp_settle][0]
    assert abs(terminal - proceeds) < 1e-9
    assert early_div not in [d for d, _ in flows]


def test_covered_write_cashflows_loan_and_interest():
    # m=50% on S=270.49 -> loan=135.245; interest accrues and is repaid at exit
    loan = 135.245
    flows = finance.covered_write_cashflows(
        equity=57.945, loan=loan, interest_rate=0.0734, dividends=[],
        reinvest_rate=0.0, trade_settle=dt.date(2026, 6, 17),
        exp_settle=dt.date(2026, 9, 21), proceeds=195.0)
    accrued = loan * 0.0734 * 96 / 365
    terminal = flows[-1][1]
    assert abs(terminal - (195.0 - loan - accrued)) < 1e-9
