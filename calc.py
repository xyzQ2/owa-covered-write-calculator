"""Pure, network-free covered-write return math for the OWA calculator.

This is a WRITE calculator: the user sells the option, so the premium received
is the bid (with fallbacks). All functions here are deterministic and take plain
numbers / a DataFrame — no I/O.
"""
from __future__ import annotations

import math

import finance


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


def _annual_simple(simple: float, days: int) -> float:
    return simple * (365.0 / max(int(days), 1))


def compute(df, *, spot, side, days, trade_settle, exp_settle,
            div_raw, div_schedule, reinvest,
            margin, interest, commission, compound):
    """Add Bloomberg-OWA covered-write analytics to a chain DataFrame.

    Output columns: Price, TVal, Equity, StandstillCoC, StandstillAnnual, Breakeven,
    BreakevenAnnual, ExercisedCoC, ExercisedAnnual, Exercised. *CoC = cash-on-cash simple
    period return; *Annual = simple-annualized (compound=False) or XIRR (compound=True);
    BreakevenAnnual = ExercisedAnnual (per the screen).

    days must equal days_between_settlements(trade_settle, exp_settle); used for both
    annualization and interest accrual so they stay consistent with finance.covered_write_cashflows.
    """
    S = _num(spot)
    m = _num(margin)
    i = _num(interest)
    c = _num(commission)
    Dr = _num(div_raw) if side == "call" else 0.0          # puts: no dividend credit
    sched = div_schedule if side == "call" else []
    out = df.copy()
    cols = ["Price", "TVal", "Equity", "StandstillCoC", "StandstillAnnual",
            "Breakeven", "BreakevenAnnual", "ExercisedCoC", "ExercisedAnnual"]
    rows = []
    for _, r in out.iterrows():
        K = _num(r["Strike"])
        P = write_price(r.get("Bid"), r.get("Ask"), r.get("Mark"), r.get("Last"))
        rec = {k: math.nan for k in cols}
        rec["Exercised"] = False
        rec["Price"] = P
        if math.isnan(P):
            rows.append(rec)
            continue

        tv = time_value(P, S, K, side)
        rec["TVal"] = tv
        basis = S if side == "call" else K          # underlying value financed
        equity = m * basis - P + c
        loan = (1.0 - m) * basis
        interest_cost = loan * i * max(int(days), 1) / 365.0
        rec["Equity"] = equity
        if equity <= 0 or math.isnan(equity):
            rows.append(rec)
            continue

        if side == "call":
            rec["Exercised"] = S > K
            std_income = tv + Dr - interest_cost
            exr_income = (K - S) + P + Dr - interest_cost
            rec["Breakeven"] = S - P - Dr
            std_proceeds = S - max(0.0, S - K)        # min(S,K): assigned if ITM
            exr_proceeds = K
        else:  # put (cash-secured), documented extension
            rec["Exercised"] = S < K
            std_income = tv - interest_cost
            exr_income = tv - interest_cost
            rec["Breakeven"] = K - P
            std_proceeds = min(S, K)
            exr_proceeds = min(S, K)

        rec["StandstillCoC"] = std_income / equity
        rec["ExercisedCoC"] = exr_income / equity

        if compound:
            std_irr = finance.xirr(finance.covered_write_cashflows(
                equity, loan, i, sched, _num(reinvest), trade_settle, exp_settle, std_proceeds))
            exr_irr = finance.xirr(finance.covered_write_cashflows(
                equity, loan, i, sched, _num(reinvest), trade_settle, exp_settle, exr_proceeds))
            rec["StandstillAnnual"] = std_irr
            rec["ExercisedAnnual"] = exr_irr
        else:
            rec["StandstillAnnual"] = _annual_simple(rec["StandstillCoC"], days)
            rec["ExercisedAnnual"] = _annual_simple(rec["ExercisedCoC"], days)

        rec["BreakevenAnnual"] = rec["ExercisedAnnual"]   # per the screen
        rows.append(rec)

    for col in cols + ["Exercised"]:
        out[col] = [row[col] for row in rows]
    return out
