import math

import pandas as pd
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


def test_annualize_simple():
    # 5% over ~73 days, simple: 0.05 * 365/73 = 0.25
    assert round(calc.annualize(0.05, days=73, compound=False), 4) == 0.25


def test_annualize_compound():
    val = calc.annualize(0.05, days=73, compound=True)
    # (1.05)^(365/73) - 1 = 1.05^5 - 1 = 0.27628...
    assert round(val, 4) == 0.2763


def test_annualize_days_guard():
    # days < 1 collapses to 1 -> A=365, simple stays finite (no div-by-zero)
    assert calc.annualize(0.01, days=0, compound=False) == round(0.01 * 365, 10)


def test_annualize_compound_negative_base_falls_back_to_simple():
    # 1 + r <= 0 -> cannot raise to fractional power; fall back to simple annual
    r = -1.5
    assert calc.annualize(r, days=73, compound=True) == calc.annualize(r, days=73, compound=False)


def _chain():
    # two call strikes around spot ~270.49
    return pd.DataFrame(
        [
            {"Strike": 195.0, "Bid": 77.30, "Ask": 80.45, "Mark": 78.0, "Last": 79.0},
            {"Strike": 280.0, "Bid": 3.00, "Ask": 3.40, "Mark": 3.2, "Last": 3.1},
            {"Strike": 300.0, "Bid": 0.0, "Ask": 0.0, "Mark": 0.0, "Last": 0.0},  # no price
        ]
    )


def test_compute_call_columns_and_values():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    expected = {"Price", "TVal", "StandstillSimple", "StandstillAnnual",
                "Breakeven", "ExercisedSimple", "ExercisedAnnual", "Exercised"}
    assert expected.issubset(out.columns)

    itm = out.loc[out["Strike"] == 195.0].iloc[0]
    assert itm["Price"] == 77.30
    assert round(itm["TVal"], 2) == 1.81
    # ND = S - P = 270.49 - 77.30 = 193.19 ; standstill = (TVal + 0)/ND
    assert round(itm["StandstillSimple"], 5) == round(1.81 / 193.19, 5)
    # Breakeven = S - P - D
    assert round(itm["Breakeven"], 2) == round(270.49 - 77.30, 2)
    assert bool(itm["Exercised"]) is True  # S > K -> will be called


def test_compute_otm_call_not_exercised():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    otm = out.loc[out["Strike"] == 280.0].iloc[0]
    assert bool(otm["Exercised"]) is False  # S < K
    # Exercised (if-called) Simple = ((K - S) + P + D)/ND
    nd = 270.49 - 3.00
    assert round(otm["ExercisedSimple"], 5) == round(((280.0 - 270.49) + 3.00) / nd, 5)


def test_compute_no_price_row_is_nan():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    dead = out.loc[out["Strike"] == 300.0].iloc[0]
    assert math.isnan(dead["Price"])
    assert math.isnan(dead["StandstillSimple"])
    assert bool(dead["Exercised"]) is False


def test_compute_put_side():
    df = pd.DataFrame([{"Strike": 100.0, "Bid": 6.0, "Ask": 6.4, "Mark": 6.2, "Last": 6.1}])
    out = calc.compute(df, spot=95.0, dividends=0.0, days=30, side="put", compound=False)
    row = out.iloc[0]
    ni = 100.0 - 6.0  # K - P
    assert round(row["TVal"], 2) == 1.00
    assert round(row["StandstillSimple"], 5) == round(1.00 / ni, 5)
    assert round(row["Breakeven"], 2) == 94.00  # K - P
    assert round(row["ExercisedSimple"], 5) == round(6.0 / ni, 5)
    assert bool(row["Exercised"]) is True  # S < K -> assigned


def test_time_value_nan_spot_propagates():
    assert math.isnan(calc.time_value(price=2.0, spot=float('nan'), strike=100.0, side='call'))


def test_time_value_nan_price_propagates():
    assert math.isnan(calc.time_value(price=float('nan'), spot=100.0, strike=95.0, side='call'))


def test_compute_call_with_dividends():
    # ITM call: Strike=195, Bid=77.30, spot=270.49, dividends=1.50, days=96, compound=False
    # TVal = P - intrinsic = 77.30 - (270.49 - 195) = 77.30 - 75.49 = 1.81
    # Breakeven = S - P - D = 270.49 - 77.30 - 1.50
    # StandstillSimple = (TVal + D) / (S - P) = (TVal + 1.50) / (270.49 - 77.30)
    S, P, K, D = 270.49, 77.30, 195.0, 1.50
    tv = round(P - (S - K), 2)  # 1.81
    expected_breakeven = round(S - P - D, 2)
    expected_standstill = round((tv + D) / (S - P), 5)

    df = pd.DataFrame([{"Strike": K, "Bid": P, "Ask": 0.0, "Mark": 0.0, "Last": 0.0}])
    out = calc.compute(df, spot=S, dividends=D, days=96, side="call", compound=False)
    row = out.iloc[0]

    assert round(row["Breakeven"], 2) == expected_breakeven
    assert round(row["StandstillSimple"], 5) == expected_standstill
