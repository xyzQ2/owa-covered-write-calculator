import datetime as dt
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


# Screenshot oracle: IBM, Trade-settle 17-Jun-2026, Exp-settle 21-Sep-2026, days=96,
# S=270.49, one dividend ex 10-Aug-2026 amount 1.69, reinvest 3.67%, margin 100%, comm 0.
TS, ES = dt.date(2026, 6, 17), dt.date(2026, 9, 21)
DIVSCHED = [(dt.date(2026, 8, 10), 1.69)]
DIVRAW = 1.69


def _chain():
    return pd.DataFrame([
        {"Strike": 195.0, "Bid": 77.30, "Ask": 80.45, "Mark": 78.0, "Last": 79.0},
        {"Strike": 290.0, "Bid": 17.10, "Ask": 17.85, "Mark": 17.2, "Last": 17.0},
    ])


def _compute_calls(compound=False, margin=1.0, interest=0.0734, commission=0.0):
    return calc.compute(
        _chain(), spot=270.49, side="call", days=96,
        trade_settle=TS, exp_settle=ES,
        div_raw=DIVRAW, div_schedule=DIVSCHED, reinvest=0.0367,
        margin=margin, interest=interest, commission=commission, compound=compound)


def test_compute_columns_present():
    out = _compute_calls()
    expected = {"Price", "TVal", "Equity", "StandstillCoC", "StandstillAnnual",
                "Breakeven", "BreakevenAnnual", "ExercisedCoC", "ExercisedAnnual", "Exercised"}
    assert expected.issubset(out.columns)


def test_compute_matches_screenshot_itm_195():
    out = _compute_calls()
    r = out.loc[out["Strike"] == 195.0].iloc[0]
    assert r["Price"] == 77.30
    assert round(r["TVal"], 2) == 1.81
    assert round(r["StandstillCoC"] * 100, 2) == 1.81
    assert round(r["StandstillAnnual"] * 100, 2) == 6.89      # simple mode: CoC * 365/96
    assert round(r["Breakeven"], 2) == 191.50
    assert round(r["ExercisedCoC"] * 100, 2) == 1.81          # ITM: standstill == exercised
    assert round(r["ExercisedAnnual"] * 100, 2) == 6.89
    assert bool(r["Exercised"]) is True


def test_compute_matches_screenshot_otm_290():
    out = _compute_calls()
    r = out.loc[out["Strike"] == 290.0].iloc[0]
    assert round(r["StandstillCoC"] * 100, 2) == 7.42
    assert round(r["StandstillAnnual"] * 100, 2) == 28.19
    assert round(r["Breakeven"], 2) == 251.70
    assert round(r["ExercisedCoC"] * 100, 2) == 15.12
    assert round(r["ExercisedAnnual"] * 100, 2) == 57.47
    assert bool(r["Exercised"]) is False


def test_compound_mode_annual_is_xirr_and_exceeds_simple():
    simp = _compute_calls(compound=False)
    comp = _compute_calls(compound=True)
    s = simp.loc[simp["Strike"] == 290.0].iloc[0]
    c = comp.loc[comp["Strike"] == 290.0].iloc[0]
    # XIRR (compound) annual should exceed the simple annualization for a positive return
    assert c["ExercisedAnnual"] > s["ExercisedAnnual"]
    # CoC is unaffected by the Simple/Compound toggle
    assert round(c["ExercisedCoC"], 6) == round(s["ExercisedCoC"], 6)


def test_standstill_coc_consistent_with_standstill_irr_itm():
    # C1 regression: with proceeds=min(S,K) the standstill IRR exists & is positive for ITM
    out = _compute_calls(compound=True)
    r = out.loc[out["Strike"] == 195.0].iloc[0]
    assert not math.isnan(r["StandstillAnnual"]) and r["StandstillAnnual"] > 0


def test_margin_below_100_interest_reduces_income():
    lev = _compute_calls(margin=0.5, interest=0.0734)
    lev0 = _compute_calls(margin=0.5, interest=0.0)
    l = lev.loc[lev["Strike"] == 290.0].iloc[0]
    l0 = lev0.loc[lev0["Strike"] == 290.0].iloc[0]
    full = _compute_calls(margin=1.0)
    f = full.loc[full["Strike"] == 290.0].iloc[0]
    assert l["Equity"] < f["Equity"]            # less equity at risk under leverage
    # with a non-zero margin loan, a positive interest cost lowers CoC vs zero-interest
    assert l["StandstillCoC"] < l0["StandstillCoC"]


def test_time_value_nan_spot_propagates():
    assert math.isnan(calc.time_value(price=2.0, spot=float('nan'), strike=100.0, side='call'))


def test_time_value_nan_price_propagates():
    assert math.isnan(calc.time_value(price=float('nan'), spot=100.0, strike=95.0, side='call'))


def _put_chain():
    # spot=270.49; Strike=280 is ITM (S<K), Strike=260 is OTM (S>K)
    return pd.DataFrame([
        {"Strike": 260.0, "Bid": 3.40, "Ask": 3.60, "Mark": 3.50, "Last": 3.45},
        {"Strike": 280.0, "Bid": 11.20, "Ask": 11.60, "Mark": 11.40, "Last": 11.30},
    ])


def _compute_puts():
    return calc.compute(
        _put_chain(), spot=270.49, side="put", days=96,
        trade_settle=TS, exp_settle=ES,
        div_raw=DIVRAW, div_schedule=DIVSCHED, reinvest=0.0367,
        margin=1.0, interest=0.0734, commission=0.0, compound=False)


def test_put_exercised_flag_itm_and_otm():
    out = _compute_puts()
    itm = out.loc[out["Strike"] == 280.0].iloc[0]
    otm = out.loc[out["Strike"] == 260.0].iloc[0]
    assert bool(itm["Exercised"]) is True    # S < K -> ITM put
    assert bool(otm["Exercised"]) is False   # S > K -> OTM put


def test_put_exercised_coc_equals_standstill_coc():
    # puts: std_income == exr_income (both = tv - interest_cost) so CoC must match
    out = _compute_puts()
    for _, row in out.iterrows():
        assert round(row["ExercisedCoC"], 10) == round(row["StandstillCoC"], 10)


def test_put_breakeven():
    out = _compute_puts()
    itm = out.loc[out["Strike"] == 280.0].iloc[0]
    otm = out.loc[out["Strike"] == 260.0].iloc[0]
    assert round(itm["Breakeven"], 2) == round(280.0 - itm["Price"], 2)
    assert round(otm["Breakeven"], 2) == round(260.0 - otm["Price"], 2)
