# OWA v2 — Dividends, IRR, Margin/Interest, Bloomberg Layout — Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the working Covered Option Write Calculator into a Bloomberg-OWA replica: dividends, leverage (Margin/Interest), cash-on-cash + true dated-cashflow XIRR for Standstill and Exercised, and the full multi-level Bloomberg input panel and table.

**Architecture:** Three new pure, network-free modules — `dates.py` (T+1 settlement), `finance.py` (xirr + leveraged cashflow builder), `dividends.py` (schedule projection) — wired by an extended `calc.py`. `schwab_data.py` gains a dividend-frequency field; `app.py` and `style.css` are reworked for the input panel and multi-level grouped table. Every Standstill/Exercised/Breakeven/Simple-Annual value is regression-tested against the IBM screenshot (rows 195/200/290/310).

**Tech Stack:** Python 3, Streamlit, schwab-py 1.5.1, pandas, `holidays`, python-dotenv, pytest.

**Spec:** `docs/specs/2026-06-18-owa-v2-dividends-irr-bloomberg-design.md`
**Working dir for all paths:** `/Users/qboy/Downloads/hft/owa/`. Run git via `git -C /Users/qboy/Downloads/hft/owa`; venv python `/Users/qboy/Downloads/hft/owa/.venv/bin/python`; run pytest from the repo dir so top-level modules import.

**Verified constants (from the screenshot, used as test oracles):** S=270.49, Trade 16-Jun-2026 → settle 17-Jun, Exp 18-Sep-2026 → settle 21-Sep, days=96, dividend ex 10-Aug-2026 amount 1.69, reinvest 3.67%. At Margin 100%/commission 0:

| Strike | Price | CoC Std | Ann Std (simple) | Breakeven | CoC Exer | Ann Exer (simple) |
|--------|-------|---------|------------------|-----------|----------|-------------------|
| 195 | 77.30 | 1.81% | 6.89% | 191.50 | 1.81% | 6.89% |
| 200 | 72.85 | 2.05% | 7.79% | 195.95 | 2.05% | 7.79% |
| 290 | 17.10 | 7.42% | 28.19% | 251.70 | 15.12% | 57.47% |
| 310 | 11.25 | 4.99% | 18.98% | 257.55 | 20.23% | 76.92% |

---

## Chunk 1: Pure engines — dates, finance (xirr), dividends

### Task 1: Add the `holidays` dependency

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Append `holidays` to `requirements.txt`**

Add this line:
```
holidays>=0.50
```

- [ ] **Step 2: Install and verify**

Run: `/Users/qboy/Downloads/hft/owa/.venv/bin/pip install -r requirements.txt -q && /Users/qboy/Downloads/hft/owa/.venv/bin/python -c "import holidays; print('holidays', holidays.__version__)"`
Expected: prints a holidays version, no error.

- [ ] **Step 3: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add requirements.txt
git -C /Users/qboy/Downloads/hft/owa commit -m "chore: add holidays dependency for settlement dates"
```

---

### Task 2: `owa_dates.py` — T+1 settlement and days-between

**Files:**
- Create: `owa_dates.py`  (named `owa_dates`, NOT `dates`, to avoid shadowing stdlib `datetime` ergonomics)
- Test: `tests/test_dates.py`

- [ ] **Step 1: Write the failing test**

`tests/test_dates.py`:
```python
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
```

Note: the module is named `owa_dates` (not `dates`) to avoid shadowing any stdlib/`datetime` confusion; import it as `owa_dates`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_dates.py -q`
Expected: FAIL (`ModuleNotFoundError: owa_dates`).

- [ ] **Step 3: Write minimal implementation**

`owa_dates.py`:
```python
"""T+1 settlement dates and holding-period day counts (US market holidays).

Pure, network-free. Used to annualize returns over the settle-to-settle window,
matching the Bloomberg 'N Days between Settlements' figure.
"""
from __future__ import annotations

import datetime as dt

import holidays

# NYSE market holiday calendar (covers the settlement window for US equities/options).
_CAL = holidays.NYSE()


def _next_business_day(d: dt.date) -> dt.date:
    nd = d + dt.timedelta(days=1)
    while nd.weekday() >= 5 or nd in _CAL:
        nd += dt.timedelta(days=1)
    return nd


def settlement_date(trade_date: dt.date) -> dt.date:
    """T+1 settlement: the next NYSE business day after the trade/expiration date."""
    return _next_business_day(trade_date)


def days_between_settlements(trade_date: dt.date, expiry_date: dt.date) -> int:
    """Calendar days between the two settlement dates (the annualization basis)."""
    return (settlement_date(expiry_date) - settlement_date(trade_date)).days
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_dates.py -q`
Expected: PASS (3 passed).

**Before relying on the calendar, confirm one constructor resolves** at the installed version:
`/Users/qboy/Downloads/hft/owa/.venv/bin/python -c "import holidays; print(bool(holidays.NYSE()))"`.
If `holidays.NYSE()` raises, change `_CAL = holidays.NYSE()` to
`_CAL = holidays.financial_holidays("NYSE")` and re-run. (The 96-day oracle is independent of the
calendar choice — 17-Jun and 21-Sep are neither weekends nor holidays — so only the import must
resolve; correctness of the result is not at risk.)

- [ ] **Step 5: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add owa_dates.py tests/test_dates.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(dates): T+1 settlement and days-between-settlements"
```

---

### Task 3: `finance.py` — XIRR solver

**Files:**
- Create: `finance.py`
- Test: `tests/test_finance.py`

- [ ] **Step 1: Write the failing test**

`tests/test_finance.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_finance.py -q`
Expected: FAIL (`AttributeError: module 'finance' has no attribute 'xirr'`).

- [ ] **Step 3: Write minimal implementation**

`finance.py`:
```python
"""Time-value engine: XIRR solver + leveraged covered-write cash-flow builder.

Pure and network-free. Option/domain semantics live in calc.py; this module only
knows about dated cash flows.
"""
from __future__ import annotations

import datetime as dt
import math


def xirr(cashflows: list[tuple[dt.date, float]],
         lo: float = -0.9999, hi: float = 100.0,
         tol: float = 1e-7, max_iter: int = 200) -> float:
    """Annualized IRR solving sum(cf / (1+r)^(days/365)) = 0 via bisection.

    Returns NaN if there is no sign change over [lo, hi] (no bracketed root) or the
    inputs are degenerate.
    """
    if not cashflows:
        return math.nan
    t0 = min(d for d, _ in cashflows)

    def npv(r: float) -> float:
        return sum(cf / ((1.0 + r) ** ((d - t0).days / 365.0)) for d, cf in cashflows)

    f_lo, f_hi = npv(lo), npv(hi)
    if math.isnan(f_lo) or math.isnan(f_hi) or f_lo * f_hi > 0:
        return math.nan
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol:
            return mid
        if f_lo * f_mid < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_finance.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add finance.py tests/test_finance.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(finance): bisection XIRR solver"
```

---

### Task 4: `finance.py` — leveraged covered-write cash-flow builder

**Files:**
- Modify: `finance.py`
- Test: `tests/test_finance.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_finance.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_finance.py -q`
Expected: FAIL (`covered_write_cashflows` not defined).

- [ ] **Step 3: Write minimal implementation**

Append to `finance.py`:
```python
def covered_write_cashflows(equity: float, loan: float, interest_rate: float,
                            dividends: list[tuple[dt.date, float]], reinvest_rate: float,
                            trade_settle: dt.date, exp_settle: dt.date,
                            proceeds: float) -> list[tuple[dt.date, float]]:
    """Dated cash flows for a leveraged covered write (per share).

    -equity at trade_settle (premium and borrowed amount are already netted into equity);
    +amount at each dividend ex-date; the reinvestment growth of each dividend credited at
    exit; +(proceeds - loan - accruedInterest) at exp_settle. At loan=0 the loan/interest
    terms vanish.
    """
    days = (exp_settle - trade_settle).days
    accrued_interest = loan * interest_rate * days / 365.0
    terminal = proceeds - loan - accrued_interest
    flows = [(trade_settle, -equity)]
    for ex_date, amount in dividends:
        flows.append((ex_date, amount))
        terminal += amount * ((1.0 + reinvest_rate) ** ((exp_settle - ex_date).days / 365.0) - 1.0)
    flows.append((exp_settle, terminal))
    return flows
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_finance.py -q`
Expected: PASS (7 passed total).

- [ ] **Step 5: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add finance.py tests/test_finance.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(finance): leveraged covered-write cashflow builder"
```

---

### Task 5: `dividends.py` — schedule projection

**Files:**
- Create: `dividends.py`
- Test: `tests/test_dividends.py`

- [ ] **Step 1: Write the failing test**

`tests/test_dividends.py`:
```python
import datetime as dt
import dividends


def test_project_single_quarterly_dividend_in_window():
    sched = dividends.project_schedule(
        next_ex_date=dt.date(2026, 8, 10), per_payment=1.69, frequency=4,
        window_start=dt.date(2026, 6, 17), window_end=dt.date(2026, 9, 21))
    assert sched == [(dt.date(2026, 8, 10), 1.69)]


def test_half_open_window_boundaries():
    # ex-date == window_start is EXCLUDED; == window_end is INCLUDED.
    # window_end is before the next quarterly step (Sep 17) so the boundary date is the only
    # candidate, isolating the lower-bound exclusion (forward projection is tested elsewhere).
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


def test_raw_total():
    assert dividends.raw_total([(dt.date(2026, 8, 10), 1.69), (dt.date(2026, 11, 10), 1.69)]) == 3.38
    assert dividends.raw_total([]) == 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_dividends.py -q`
Expected: FAIL (`ModuleNotFoundError: dividends`).

- [ ] **Step 3: Write minimal implementation**

`dividends.py`:
```python
"""Project a stock's dividend schedule into a holding window.

Pure, network-free. The reinvest rate is NOT applied here (reinvestment lives in
finance.covered_write_cashflows); this module only enumerates dated dividend principals.
"""
from __future__ import annotations

import calendar
import datetime as dt


def _add_months(d: dt.date, n: int) -> dt.date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def project_schedule(next_ex_date, per_payment, frequency,
                     window_start: dt.date, window_end: dt.date):
    """Forward-only ex-date schedule within the half-open window (window_start, window_end].

    Steps forward by 12/frequency months from next_ex_date. Forward-only is complete because
    next_ex_date is the next ex-date at/after today and window_start = trade_settle >= today.
    """
    if next_ex_date is None or not per_payment or per_payment <= 0 or not frequency:
        return []
    step = max(1, round(12 / frequency))
    out = []
    d = next_ex_date
    for _ in range(64):  # guard against runaway loops
        if d > window_end:
            break
        if window_start < d <= window_end:
            out.append((d, float(per_payment)))
        d = _add_months(d, step)
    return out


def raw_total(schedule) -> float:
    """Sum of dividend principals actually received in the window."""
    return sum(a for _, a in schedule)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_dividends.py -q`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add dividends.py tests/test_dividends.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(dividends): forward-only schedule projection + raw_total"
```

---

## Chunk 2: calc.py rework + schwab_data dividend frequency

### Task 6: `calc.py` — v2 `compute` (calls verified vs screenshot)

**Files:**
- Modify: `calc.py` (keep `_num`, `write_price`, `_intrinsic`, `time_value`, **and `annualize`**; stop calling `annualize` from `compute` — the v2 inlines `_annual_simple` — and replace `compute`)
- Modify: `tests/test_calc.py` (replace the v1 `compute` tests with v2; keep write_price/time_value tests)

The v2 `compute` supersedes v1's. Keep the existing pure helpers (`_num`, `write_price`,
`time_value`, `_intrinsic`, **and `annualize`**) and their tests unchanged. Remove ONLY the v1
`compute` and its `compute`-specific tests. **Do NOT delete `annualize`** — the retained
`test_annualize_*` tests in `tests/test_calc.py` still call it directly, so removing it breaks
them. (The v2 `compute` inlines its own `_annual_simple`; `annualize` simply stays alongside.)

**Put-side note (documented extension, screenshot is calls-only):** for `side="put"`
(cash-secured put write) use `equity = m·K − P + c`, `loan = (1−m)·K`, no dividend credit
(`Dᵣ` term = 0, empty schedule passed to XIRR), `TVal = P − max(0,K−S)`, Standstill/Exercised
income `= TVal − interestCost`, Breakeven `= K − P`, proceeds for XIRR `= P + min(S,K)` is NOT
used — instead model the CSP exit as `proceeds = min(S, K)` against `equity = m·K − P`. Calls
are the verified path; puts reuse the same machinery with these substitutions.

- [ ] **Step 1: Write the failing test (v2 compute, calls vs screenshot)**

Replace the v1 `compute` tests in `tests/test_calc.py` with:
```python
import datetime as dt
import pandas as pd
import math
import calc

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_calc.py -q`
Expected: FAIL (v2 `compute` signature/columns not present).

- [ ] **Step 3: Write minimal implementation**

In `calc.py`, ensure the imports at top include:
```python
import math
import pandas as pd
import finance
```
Replace the v1 `compute` (leave `annualize` defined — the retained `test_annualize_*` tests
call it; the v2 code inlines its own `_annual_simple`) with:
```python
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
        days_i = (exp_settle - trade_settle).days
        interest_cost = loan * i * days_i / 365.0
        rec["Equity"] = equity
        if equity <= 0:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_calc.py -q`
Expected: PASS (write_price/time_value tests + the new v2 compute tests).

- [ ] **Step 5: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add calc.py tests/test_calc.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(calc): v2 compute — leverage, dividends, XIRR, screenshot-verified"
```

---

### Task 7: `schwab_data.py` — dividend frequency + per-payment

**Files:**
- Modify: `schwab_data.py` (`get_underlying`)
- Modify: `tests/test_flatten.py` is unaffected; add a tiny pure test for the frequency default in a new `tests/test_underlying_div.py` using a fake payload via a small helper.

To keep `get_underlying` testable without network, factor the fundamental→dict mapping into a
pure helper `_parse_underlying(ticker, payload)` and have `get_underlying` call it.

- [ ] **Step 1: Write the failing test**

`tests/test_underlying_div.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_underlying_div.py -q`
Expected: FAIL (`_parse_underlying` not defined / no `div_freq`).

- [ ] **Step 3: Write minimal implementation**

In `schwab_data.py`, refactor `get_underlying` to delegate to a pure parser and add the new
fields. Also **delete the now-unused v1 `dividends_before(...)` helper** — v2 computes the
dividend schedule via `dividends.project_schedule` and no longer calls it (confirm with
`grep -rn dividends_before .` showing no remaining callers before removing).
```python
def _parse_underlying(ticker: str, data: dict) -> dict:
    payload = data.get(ticker) or data.get(ticker.upper())
    if payload is None:
        raise KeyError(f"ticker {ticker!r} not found in quote response; got keys: {list(data)}")
    quote = payload.get("quote", {})
    fund = payload.get("fundamental", {})
    spot = next((quote.get(k) for k in ("lastPrice", "mark", "closePrice")
                 if quote.get(k) is not None), None)
    ex = fund.get("divExDate")
    ex_date = None
    if ex:
        try:
            ex_date = dt.date.fromisoformat(str(ex)[:10])
        except ValueError:
            ex_date = None
    div_amount = fund.get("divAmount") or 0.0
    div_freq = fund.get("divFreq") or 4          # NOTE: verify field name live; default quarterly
    per_payment = (div_amount / div_freq) if div_freq else 0.0
    return {
        "spot": float(spot) if spot is not None else None,
        "net_change": quote.get("netChange"),
        "div_amount": div_amount,
        "div_freq": div_freq,
        "per_payment": per_payment,
        "div_ex_date": ex_date,
        "div_yield": fund.get("divYield"),
    }


def get_underlying(ticker: str) -> dict:
    """Spot, day change, and dividend info (amount, frequency, per-payment, next ex-date).

    Dividend field names (divAmount/divExDate/divYield) verified live 2026-06; divFreq is the
    one unconfirmed field — verify on first live run, default quarterly (4).
    """
    c = _client()
    r = c.get_quote(ticker)
    r.raise_for_status()
    return _parse_underlying(ticker, r.json())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest tests/test_underlying_div.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Live field-name verification (manual, non-blocking)**

Run:
```bash
cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -c "
import schwab_data as s
u = s.get_underlying('IBM'); print(u)
"
```
Expected: prints spot, div_amount, div_freq, per_payment, div_ex_date. If `div_freq` is None or
wrong (per_payment not ≈ a sensible quarterly figure), inspect the raw `fundamental` block and
fix the `divFreq` key name; re-run. If the token is expired (KeyError/401), note it and proceed
(DONE_WITH_CONCERNS) — do not run interactive OAuth.

- [ ] **Step 6: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add schwab_data.py tests/test_underlying_div.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(data): dividend frequency + per-payment in get_underlying"
```

---

## Chunk 3: Bloomberg UI — input panel + multi-level table

### Task 8: `style.css` — multi-level header styling

**Files:**
- Modify: `style.css`

- [ ] **Step 1: Append grouped-header styles**

Add to `style.css`:
```css
/* multi-level grouped header */
table.owa tr.grp th { color:#ff9900; border-bottom:1px solid #333; text-align:center;
  font-size:11px; letter-spacing:.5px; }
table.owa tr.grp th.spacer { border-bottom:none; }
table.owa tr.sub th { color:#33ccff; border-bottom:1px solid #555; }
table.owa td.div, table.owa th.div { color:#ffcc66; }
.owa-panel { background:#000; color:#ff9900; font-family:Menlo,Consolas,monospace;
  font-size:12px; padding:6px 10px; border-bottom:1px solid #333; }
.owa-panel .lbl { color:#33ccff; } .owa-panel .val { color:#ffd400; }
```

- [ ] **Step 2: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add style.css
git -C /Users/qboy/Downloads/hft/owa commit -m "style: multi-level grouped header + input panel theme"
```

---

### Task 9: `app.py` — Bloomberg input panel + multi-level table

**Files:**
- Modify: `app.py` (rework inputs + table render; keep auth/cache/error patterns)

`app.py` stays pure glue. It builds the input panel, derives settlement dates via `owa_dates`,
the dividend schedule via `dividends`, calls `calc.compute`, and renders a two-row (grouped)
HTML header table.

- [ ] **Step 1: Rewrite `app.py`**

```python
"""OWA — Covered Option Write Calculator (Bloomberg replica).

UI glue only: inputs -> schwab_data (I/O) -> dividends/owa_dates -> calc (math)
-> terminal-styled multi-level HTML table.
"""
import math
import pathlib
import datetime as dt
import html as _html

import streamlit as st

import schwab_data
import owa_dates
import dividends
import calc

st.set_page_config(page_title="OWA — Covered Write Calculator", layout="wide")
_CSS = (pathlib.Path(__file__).parent / "style.css").read_text()
st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def _expirations(ticker):
    return schwab_data.list_expirations(ticker)


@st.cache_data(ttl=30)
def _underlying(ticker):
    return schwab_data.get_underlying(ticker)


@st.cache_data(ttl=30)
def _chain(ticker, side, expiry):
    return schwab_data.get_chain(ticker, side, expiry)


def _fmt(x, pct=False, dp=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x*100:.2f}%" if pct else f"{x:.{dp}f}"


def _err(msg):
    st.markdown(f"<div class='owa-wrap'><div class='owa-head owa-down'>{msg}</div></div>",
                unsafe_allow_html=True)
    st.stop()


# ---- Row 1 inputs: ticker / side / expiry --------------------------------
c1, c2, c3 = st.columns([2, 1, 2])
ticker = c1.text_input("Security", value="IBM").strip().upper()
ticker_esc = _html.escape(ticker)
side = c2.radio("Side", ["call", "put"], horizontal=True,
                format_func=lambda s: "Calls" if s == "call" else "Puts")
if not ticker:
    st.stop()
try:
    exps = _expirations(ticker)
except Exception as e:  # noqa: BLE001
    _err(f"Error loading {ticker_esc}: {_html.escape(str(e))}")
if not exps:
    _err("No optionable expirations.")
default = schwab_data._next_monthly(exps)
if default is None:
    _err("No future expirations available.")
expiry = c3.selectbox("Expiry", exps, index=exps.index(default) if default in exps else 0,
                      format_func=lambda d: d.strftime("%d-%b-%Y"))

# ---- Underlying + dividend prefill ---------------------------------------
u = _underlying(ticker)
spot = u["spot"]
if spot is None:
    _err("No underlying price.")

# ---- Row 2 inputs: Bloomberg calculator panel ----------------------------
p1, p2, p3, p4 = st.columns(4)
price = p1.number_input("Price", value=float(spot), step=0.01, format="%.2f")
margin = p1.number_input("Margin %", value=100.0, step=1.0) / 100.0
interest = p1.number_input("Interest %", value=7.34, step=0.01) / 100.0
comm_share = p2.number_input("Comm / Share", value=0.0, step=0.01)
comm_ctrt = p2.number_input("Comm / Contract", value=0.0, step=0.01)
trade_date = p3.date_input("Trade", value=dt.date.today())
# expiration date is the selected option expiry
compound = p4.toggle("Use Compound Interest (IRR)", value=False)
reinvest = p4.number_input("Dividend Reinvest %", value=float(u.get("div_yield") or 0.0),
                           step=0.01) / 100.0
div_amt = p4.number_input("Dividend Amt", value=float(u.get("per_payment") or 0.0), step=0.01)
div_ex = u.get("div_ex_date")

# ---- Derived dates + dividend schedule -----------------------------------
trade_settle = owa_dates.settlement_date(trade_date)
exp_settle = owa_dates.settlement_date(expiry)
days = max(owa_dates.days_between_settlements(trade_date, expiry), 1)
sched = dividends.project_schedule(div_ex, div_amt, u.get("div_freq") or 4,
                                   trade_settle, exp_settle)
div_raw = dividends.raw_total(sched)
commission = comm_share + comm_ctrt / 100.0

# ---- Data + math ---------------------------------------------------------
df = _chain(ticker, side, expiry)
if df.empty:
    _err("No options for this expiry.")
out = calc.compute(df, spot=price, side=side, days=days,
                   trade_settle=trade_settle, exp_settle=exp_settle,
                   div_raw=div_raw, div_schedule=sched, reinvest=reinvest,
                   margin=margin, interest=interest, commission=commission, compound=compound)

# ---- Panel summary line --------------------------------------------------
nc = u.get("net_change") or 0.0
cls = "owa-up" if nc >= 0 else "owa-down"
sidelbl = "Calls" if side == "call" else "Puts"
divline = (f"<span class='lbl'>Div Ex</span> <span class='val'>{div_ex:%m/%d/%y}</span> "
           f"<span class='lbl'>Amt</span> <span class='val'>{div_amt:.2f}</span> "
           f"<span class='lbl'>Tot@Exp</span> <span class='val'>{div_raw:.2f}</span>"
           ) if div_ex else "<span class='lbl'>Div</span> —"
st.markdown(
    f"<div class='owa-wrap'><div class='owa-head'>"
    f"<span class='sym'>{ticker_esc} US Equity</span> &nbsp; {price:.2f} "
    f"<span class='{cls}'>{nc:+.2f}</span> &nbsp;|&nbsp; {sidelbl} &nbsp;|&nbsp; "
    f"Trade {trade_settle:%d-%b-%y} &nbsp;|&nbsp; Exp {exp_settle:%d-%b-%y} &nbsp;|&nbsp; "
    f"{days} days &nbsp;|&nbsp; {'Compound (IRR)' if compound else 'Simple'} &nbsp;|&nbsp; {divline}"
    f"</div>", unsafe_allow_html=True)

# ---- Multi-level table ---------------------------------------------------
ann = "IRR" if compound else "Annual"
head = (
    "<table class='owa'>"
    "<tr class='grp'>"
    "<th class='spacer'></th><th class='spacer'></th><th class='spacer'></th>"
    "<th class='spacer'></th><th class='spacer'></th>"
    "<th colspan='2'>Standstill</th><th colspan='2'>Breakeven</th>"
    "<th colspan='2'>Exercised</th><th colspan='2' class='div'>Dividend</th></tr>"
    "<tr class='sub'>"
    "<th>Strike</th><th>Bid</th><th>Ask</th><th>Price</th><th>T Val</th>"
    f"<th>CoC</th><th>{ann}</th><th>Target</th><th>{ann}</th><th>CoC</th><th>{ann}</th>"
    "<th class='div'>Ex-Date</th><th class='div'>Amt</th></tr>")

div_cell_date = f"{div_ex:%m/%d/%y}" if div_ex else "—"
div_cell_amt = f"{div_amt:.2f}" if div_ex else "—"
body = []
for idx, (_, r) in enumerate(out.iterrows()):
    exc = "exercised" if r["Exercised"] else ""
    # show the dividend only on the first row (like the screen)
    dd = div_cell_date if idx == 0 else ""
    da = div_cell_amt if idx == 0 else ""
    body.append(
        f"<tr class='{exc}'>"
        f"<td class='strike'>{r['Strike']:.2f}</td>"
        f"<td>{_fmt(r['Bid'])}</td><td>{_fmt(r['Ask'])}</td>"
        f"<td class='price'>{_fmt(r['Price'])}</td><td>{_fmt(r['TVal'])}</td>"
        f"<td>{_fmt(r['StandstillCoC'], pct=True)}</td><td>{_fmt(r['StandstillAnnual'], pct=True)}</td>"
        f"<td>{_fmt(r['Breakeven'])}</td><td>{_fmt(r['BreakevenAnnual'], pct=True)}</td>"
        f"<td>{_fmt(r['ExercisedCoC'], pct=True)}</td><td>{_fmt(r['ExercisedAnnual'], pct=True)}</td>"
        f"<td class='div'>{dd}</td><td class='div'>{da}</td>"
        f"</tr>")
foot = ("</table><div class='owa-foot'>Price = bid (premium received on write). "
        "CoC = cash-on-cash (simple). IRR = dated-cashflow XIRR (Compound mode). "
        "&nbsp; e = expected exercise at expiration.</div></div>")
st.markdown(head + "".join(body) + foot, unsafe_allow_html=True)

# ---- CSV export ----------------------------------------------------------
_export_cols = ["Strike", "Bid", "Ask", "Price", "TVal", "Equity",
                "StandstillCoC", "StandstillAnnual", "Breakeven", "BreakevenAnnual",
                "ExercisedCoC", "ExercisedAnnual", "Exercised"]
_round = {k: (6 if "CoC" in k or "Annual" in k else 2) for k in _export_cols if k != "Exercised"}
st.download_button(
    "⬇ Export CSV",
    data=out[[c for c in _export_cols if c in out.columns]].round(_round).to_csv(index=False).encode("utf-8"),
    file_name=f"owa_{ticker}_{side}_{expiry:%Y-%m-%d}.csv",
    mime="text/csv",
)
```

- [ ] **Step 2: Parse + offline regression**

Run:
```bash
cd /Users/qboy/Downloads/hft/owa
.venv/bin/python -c "import ast; ast.parse(open('app.py').read()); print('parse ok')"
.venv/bin/python -m pytest tests -q
```
Expected: `parse ok`; all tests pass (dates, finance, dividends, calc, flatten, underlying_div).

- [ ] **Step 3: Headless boot + live render**

Run:
```bash
cd /Users/qboy/Downloads/hft/owa
.venv/bin/python -m streamlit run app.py --server.headless true --server.port 8772 >/tmp/owa_v2.log 2>&1 &
for i in $(seq 1 40); do code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8772/); [ "$code" = "200" ] && break; sleep 1; done
echo "http=$code"; tail -5 /tmp/owa_v2.log
pkill -f "streamlit run .*app.py"
```
Expected: `http=200`, no traceback in the log. (Full visual check of the grouped table is done by the orchestrator with a screenshot.)

- [ ] **Step 4: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add app.py
git -C /Users/qboy/Downloads/hft/owa commit -m "feat(ui): Bloomberg input panel + multi-level grouped table (dividends, IRR, margin)"
```

---

### Task 10: README + full regression

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Full offline suite**

Run: `cd /Users/qboy/Downloads/hft/owa && .venv/bin/python -m pytest -q`
Expected: all green (no network).

- [ ] **Step 2: Update README**

Add a v2 "Bloomberg mode" section: inputs (Price/Margin/Interest/Commissions/Trade/Reinvest),
the CoC vs IRR (XIRR) distinction, the Simple/Compound toggle, and that the screenshot rows
(195/200/290/310) are regression-tested.

- [ ] **Step 3: Commit**

```bash
git -C /Users/qboy/Downloads/hft/owa add README.md
git -C /Users/qboy/Downloads/hft/owa commit -m "docs: README v2 Bloomberg mode notes"
```

---

## Verification Checklist (whole feature)

- [ ] `pytest -q` green offline (dates, finance, dividends, calc, flatten, underlying_div).
- [ ] Screenshot parity at Margin 100%/comm 0: CoC = 1.81/2.05/7.42/4.99%, Simple-Annual = 6.89/7.79/28.19/18.98%, Breakeven = 191.50/195.95/251.70/257.55, Standstill≡Exercised for ITM (195/200).
- [ ] Compound mode shows XIRR > simple-annual for positive returns; CoC unchanged by the toggle.
- [ ] Settlement: 16-Jun→17-Jun, 18-Sep→21-Sep, days=96.
- [ ] `streamlit run app.py` renders the input panel + multi-level grouped table (Standstill/Breakeven/Exercised/Dividend groups), yellow Price column, `e` flag, live dividend prefill.
- [ ] Live divFreq field name verified (or quarterly default confirmed) against a real quote.
- [ ] CSV export includes the new columns.
