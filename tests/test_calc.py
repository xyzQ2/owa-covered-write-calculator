import math
import calc


def test_price_uses_bid_when_present():
    # write calculator: premium received is the bid
    assert calc.write_price(bid=77.30, ask=80.45, mark=78.0, last=79.0) == 77.30


def test_price_falls_back_to_mark_then_last():
    assert calc.write_price(bid=0, ask=80.45, mark=78.0, last=79.0) == 78.0
    assert calc.write_price(bid=0, ask=0, mark=0, last=79.0) == 79.0


def test_price_nan_when_all_missing():
    assert math.isnan(calc.write_price(bid=0, ask=0, mark=0, last=0))
    assert math.isnan(calc.write_price(bid=None, ask=None, mark=None, last=None))


def test_time_value_call_itm():
    # screenshot: S~270.49, K=195, P(bid)=77.30 -> intrinsic 75.49 -> TVal ~1.81
    tv = calc.time_value(price=77.30, spot=270.49, strike=195.0, side="call")
    assert round(tv, 2) == 1.81


def test_time_value_call_otm_is_full_premium():
    tv = calc.time_value(price=2.50, spot=100.0, strike=110.0, side="call")
    assert tv == 2.50  # no intrinsic when OTM


def test_time_value_put_itm():
    # put intrinsic = max(0, K - S)
    tv = calc.time_value(price=6.00, spot=95.0, strike=100.0, side="put")
    assert round(tv, 2) == 1.00  # intrinsic 5 -> tv 1
