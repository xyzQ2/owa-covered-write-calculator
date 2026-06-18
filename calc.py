"""Pure, network-free covered-write return math for the OWA calculator.

This is a WRITE calculator: the user sells the option, so the premium received
is the bid (with fallbacks). All functions here are deterministic and take plain
numbers / a DataFrame — no I/O.
"""
from __future__ import annotations

import math

import pandas as pd


def _num(x) -> float:
    """Coerce to float, treating None/blank as NaN."""
    if x is None:
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def write_price(bid, ask, mark, last) -> float:
    """Premium received when writing: bid if > 0, else mark, else last, else NaN.

    ``ask`` is accepted for signature symmetry but unused (you receive the bid
    when selling).
    """
    b, m, l = _num(bid), _num(mark), _num(last)
    if b > 0:
        return b
    if m > 0:
        return m
    if l > 0:
        return l
    return math.nan


def _intrinsic(spot: float, strike: float, side: str) -> float:
    if math.isnan(spot) or math.isnan(strike):
        return math.nan
    if side == "call":
        return max(0.0, spot - strike)
    return max(0.0, strike - spot)


def time_value(price: float, spot: float, strike: float, side: str) -> float:
    """Option time value = price - intrinsic value, by side."""
    return _num(price) - _intrinsic(_num(spot), _num(strike), side)


def annualize(simple: float, days: int, compound: bool) -> float:
    """Annualize a simple-period return.

    days is guarded to >= 1 to avoid divide-by-zero. Compound uses
    (1 + r)^A - 1 only when 1 + r > 0; otherwise falls back to simple annual.
    """
    r = _num(simple)
    a = 365.0 / max(int(days), 1)
    if compound and (1.0 + r) > 0:
        return (1.0 + r) ** a - 1.0
    return r * a


def compute(df: "pd.DataFrame", spot: float, dividends: float, days: int,
            side: str, compound: bool) -> "pd.DataFrame":
    """Add covered-write analytic columns to a chain DataFrame.

    Input columns required: Strike, Bid, Ask, Mark, Last.
    Output columns added: Price, TVal, StandstillSimple, StandstillAnnual,
    Breakeven, ExercisedSimple, ExercisedAnnual, Exercised (bool e-flag).
    """
    S = _num(spot)
    D = _num(dividends)
    out = df.copy()

    rows = []
    for _, r in out.iterrows():
        K = _num(r["Strike"])
        P = write_price(r.get("Bid"), r.get("Ask"), r.get("Mark"), r.get("Last"))

        rec = {
            "Price": P, "TVal": math.nan,
            "StandstillSimple": math.nan, "StandstillAnnual": math.nan,
            "Breakeven": math.nan,
            "ExercisedSimple": math.nan, "ExercisedAnnual": math.nan,
            "Exercised": False,
        }

        if not math.isnan(P):
            tv = time_value(P, S, K, side)
            rec["TVal"] = tv
            if side == "call":
                nd = S - P  # net debit
                rec["Exercised"] = S > K
                if nd > 0:
                    ss = (tv + D) / nd
                    ex = ((K - S) + P + D) / nd
                    rec["Breakeven"] = S - P - D
                    rec["StandstillSimple"] = ss
                    rec["ExercisedSimple"] = ex
                    rec["StandstillAnnual"] = annualize(ss, days, compound)
                    rec["ExercisedAnnual"] = annualize(ex, days, compound)
            else:  # put
                ni = K - P  # cash secured
                rec["Exercised"] = S < K
                if ni > 0:
                    ss = tv / ni
                    ex = P / ni
                    rec["Breakeven"] = K - P
                    rec["StandstillSimple"] = ss
                    rec["ExercisedSimple"] = ex
                    rec["StandstillAnnual"] = annualize(ss, days, compound)
                    rec["ExercisedAnnual"] = annualize(ex, days, compound)
        rows.append(rec)

    for col in ["Price", "TVal", "StandstillSimple", "StandstillAnnual",
                "Breakeven", "ExercisedSimple", "ExercisedAnnual", "Exercised"]:
        out[col] = [row[col] for row in rows]
    return out
