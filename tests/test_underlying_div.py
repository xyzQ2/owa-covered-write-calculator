import datetime as dt
import schwab_data


def test_parse_underlying_dividend_fields():
    payload = {"quote": {"lastPrice": 270.49, "netChange": 1.91},
               "fundamental": {"divAmount": 6.76, "divYield": 2.49,
                               "divExDate": "2026-08-10T00:00:00Z", "divFreq": 4}}
    u = schwab_data._parse_underlying("IBM", {"IBM": payload})
    assert u["spot"] == 270.49
    assert u["div_amount"] == 6.76
    assert u["div_freq"] == 4
    assert round(u["per_payment"], 2) == 1.69     # 6.76 / 4
    assert u["div_ex_date"] == dt.date(2026, 8, 10)


def test_parse_underlying_defaults_quarterly_when_freq_missing():
    payload = {"quote": {"lastPrice": 100.0}, "fundamental": {"divAmount": 4.0}}
    u = schwab_data._parse_underlying("X", {"X": payload})
    assert u["div_freq"] == 4
    assert u["per_payment"] == 1.0


def test_parse_underlying_divfreq_zero_defaults_quarterly_per_payment_zero():
    # divFreq=0 is falsy -> 'or 4' kicks in, div_freq becomes 4 (quarterly default);
    # per_payment = 0.0 / 4 = 0.0 since divAmount is also zero.
    payload = {"quote": {"lastPrice": 50.0},
               "fundamental": {"divAmount": 0.0, "divFreq": 0}}
    u = schwab_data._parse_underlying("Y", {"Y": payload})
    assert u["div_freq"] == 4          # falsy zero -> default quarterly
    assert u["per_payment"] == 0.0     # 0.0 / 4 == 0.0
