import datetime as dt
import owa_dates


def test_settlement_is_next_business_day():
    # Tue 16-Jun-2026 -> Wed 17-Jun
    assert owa_dates.settlement_date(dt.date(2026, 6, 16)) == dt.date(2026, 6, 17)


def test_settlement_rolls_over_weekend():
    # Fri 18-Sep-2026 -> Mon 21-Sep (skips Sat/Sun)
    assert owa_dates.settlement_date(dt.date(2026, 9, 18)) == dt.date(2026, 9, 21)


def test_days_between_settlements_matches_screen():
    # settle(17-Jun) -> settle(21-Sep) = 96 days
    assert owa_dates.days_between_settlements(dt.date(2026, 6, 16), dt.date(2026, 9, 18)) == 96


def test_settlement_bridges_thanksgiving_2026():
    # Wed 25-Nov-2026 trade -> Thu 26-Nov is Thanksgiving (NYSE holiday) -> settles Fri 27-Nov
    assert owa_dates.settlement_date(dt.date(2026, 11, 25)) == dt.date(2026, 11, 27)
