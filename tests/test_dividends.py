import datetime as dt
import dividends


def test_project_single_quarterly_dividend_in_window():
    sched = dividends.project_schedule(
        next_ex_date=dt.date(2026, 8, 10), per_payment=1.69, frequency=4,
        window_start=dt.date(2026, 6, 17), window_end=dt.date(2026, 9, 21))
    assert sched == [(dt.date(2026, 8, 10), 1.69)]


def test_half_open_window_boundaries():
    # ex-date == window_start is EXCLUDED; == window_end is INCLUDED.
    # Use a window_end before the next quarterly step (Sep 17) so the boundary date is the
    # only candidate, isolating the lower-bound exclusion.
    excluded = dividends.project_schedule(dt.date(2026, 6, 17), 1.0, 4,
                                          dt.date(2026, 6, 17), dt.date(2026, 9, 10))
    assert excluded == []
    included = dividends.project_schedule(dt.date(2026, 9, 21), 1.0, 4,
                                          dt.date(2026, 6, 17), dt.date(2026, 9, 21))
    assert included == [(dt.date(2026, 9, 21), 1.0)]


def test_multiple_quarterly_payments_in_a_long_window():
    sched = dividends.project_schedule(dt.date(2026, 2, 10), 1.0, 4,
                                       dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    # Feb, May, Aug, Nov
    assert [d.month for d, _ in sched] == [2, 5, 8, 11]


def test_no_dividend_data_returns_empty():
    assert dividends.project_schedule(None, 1.0, 4,
                                      dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []
    assert dividends.project_schedule(dt.date(2026, 8, 10), 0.0, 4,
                                      dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []


def test_project_schedule_non_positive_frequency_returns_empty():
    # frequency <= 0 must return [] (I-3 guard)
    assert dividends.project_schedule(dt.date(2026, 8, 10), 1.0, -4,
                                      dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []
    assert dividends.project_schedule(dt.date(2026, 8, 10), 1.0, 0,
                                      dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []


def test_raw_total():
    assert abs(dividends.raw_total([(dt.date(2026, 8, 10), 1.69), (dt.date(2026, 11, 10), 1.69)]) - 3.38) < 1e-9
    assert dividends.raw_total([]) == 0.0
