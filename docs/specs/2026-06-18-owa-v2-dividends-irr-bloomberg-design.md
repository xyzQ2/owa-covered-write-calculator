# OWA v2 — Dividends, IRR, Margin/Interest, Multi-level Bloomberg Layout — Design

**Date:** 2026-06-18
**Status:** Approved (pending spec review)
**Location:** `/Users/qboy/Downloads/hft/owa/`
**Supersedes/extends:** `2026-06-18-owa-covered-write-calculator-design.md` (v1)

## Purpose

Extend the v1 Covered Option Write Calculator into a faithful replica of the Bloomberg
**OWA** screen: incorporate dividend payments, leverage (Margin/Interest), and add the two
return measures the user needs — **cash-on-cash (simple)** and **IRR (true dated-cashflow
XIRR) incorporating dividends** — for both the Standstill and Exercised cases. Replicate the
full Bloomberg input panel and the multi-level grouped table columns.

Reference: Bloomberg OWA screenshot (IBM US Equity, Calls, Trade 16-Jun-2026, Exp 18-Sep-2026,
Price 270.49, Margin 100%, Interest 7.34%, Reinvest 3.67%, Tot@Exp dividend 1.69).

## Confirmed decisions (from brainstorming)

- **IRR = true dated-cashflow XIRR**: annualized rate that zeroes NPV of the actual dated
  cash flows (net debit out at trade-settle; each dividend in at its ex-date; proceeds in at
  expiration-settle).
- **Margin/Interest = leveraged**: equity = Margin%·Price − Premium + commissions; borrow
  (1−Margin%)·Price and charge Interest% over the holding period; returns are cash-on-cash on
  equity. At Margin 100% interest has no effect (reproduces the screen).
- **Core outputs**: Cash-on-cash = the Simple period return on equity; IRR = the annualized
  XIRR. Both computed for Standstill and Exercised.
- **Visual**: full Bloomberg input panel + multi-level grouped table columns.
- **Dividend model** (all confirmed): Schwab `divAmount` is the annual figure, per-payment =
  divAmount/frequency (default quarterly); ex-dates projected quarterly forward from Schwab's
  next ex-date, included when in (trade-settle, expiration-settle]; **Tot@Exp** = Σ dividends
  grown to expiration at the reinvest rate (feeds Cash-on-cash); **XIRR uses the raw dated
  dividends** (their timing is valued by the IRR itself, not the reinvest rate). Dividend Amt,
  ex-date, and reinvest rate are editable inputs pre-filled from Schwab.
- The middle **Breakeven** column group is `[Target price │ if-called annual]`, replicated
  as-is (the screen's second Breakeven column equals the Exercised annual).

## Architecture

Preserve the clean split; add three small pure modules so the new math is independently
testable, network-free, and verifiable against the screenshot.

```
owa/
  app.py          # REWORK: full Bloomberg input panel + multi-level grouped HTML table
  schwab_data.py  # EXTEND: get_underlying also returns per-payment div amount, next ex-date, frequency
  calc.py         # EXTEND: leveraged equity/income, CoC (simple), new columns, wires finance+dividends
  finance.py      # NEW: xirr() solver (bisection) + leveraged cash-flow builder
  dividends.py    # NEW: project dividend schedule into the window, grow to expiry at reinvest rate
  dates.py        # NEW: T+1 business-day settlement + days-between-settlements (US-holiday aware)
  style.css       # EXTEND: grouped multi-level header (colspan) styling
  tests/          # new tests for finance, dividends, dates; extended calc tests vs screenshot
```

### Module responsibilities

- **`dates.py`** (pure) — `settlement_date(trade_date) -> date` = T+1 NYSE business day;
  `days_between_settlements(trade_date, expiry_date) -> int`. US market holidays via the
  `holidays` library (already used elsewhere in the user's environment). No network.
  - Verified targets: settle(16-Jun-2026)=17-Jun; settle(18-Sep-2026)=21-Sep; days=96.

- **`finance.py`** (pure) — the time-value engine, no domain knowledge of options:
  - `xirr(cashflows: list[tuple[date, float]], guess=0.1) -> float` — annualized IRR solving
    Σ cfᵢ / (1+r)^(daysᵢ/365) = 0 via **bisection** on r ∈ (−0.9999, 100) (robust, no scipy).
    Returns NaN if no sign change / no convergence.
  - `covered_write_cashflows(equity, loan, interest_rate, dividends, trade_settle,
    exp_settle, proceeds) -> list[(date, amount)]` — builds the dated flows: `−equity` at
    trade_settle; `+divᵢ` at each (ex_date, amount); `+(proceeds − loan − accruedInterest)` at
    exp_settle, where accruedInterest = loan·interest_rate·days/365.

- **`dividends.py`** (pure) — `project_schedule(next_ex_date, per_payment, frequency,
  window_start, window_end) -> list[(date, amount)]`: ex-dates stepped by 12/frequency months
  (default quarterly) forward (and backward) from `next_ex_date`, filtered to
  (window_start, window_end]. `total_at_expiry(schedule, reinvest_rate, exp_settle) -> float`:
  Σ amount·(1 + reinvest_rate)^(days_to_exp/365) (the "Tot@Exp" lump for Cash-on-cash).
  - Verified: IBM annual 6.76 → quarterly 1.69; one ex-date 08/10/26 in the window;
    Tot@Exp ≈ 1.69 (≈39 days reinvest at 3.67% ≈ +0.007, rounds to 1.69).

- **`calc.py`** (EXTEND, pure) — `compute(df, S, ...)` adds the per-strike analytics using
  finance + dividends. New signature and output columns below.

- **`schwab_data.py`** (EXTEND) — `get_underlying` additionally returns `div_freq` (payments
  per year, from Schwab's dividend-frequency field; default 4) and keeps `div_amount` (annual),
  `div_ex_date` (next). `per_payment_dividend = div_amount / div_freq`. Field names verified
  against a live response on first run (frequency field name is the one unconfirmed item).

- **`app.py`** (REWORK) — input panel + grouped table; pure glue, no math.

## Calculations (per share)

Notation: `S` = Price (underlying), `K` = strike, `P` = premium received = bid (v1 rule
unchanged), `m` = Margin fraction (1.0 = 100%), `i` = Interest rate, `c` = commission per
share (per-contract/100 + per-share), `D` = Tot@Exp dividends, `days` = days between
settlements, `A = 365/days`.

- **Equity (net investment)** = `m·S − P + c`
- **Margin loan** = `(1 − m)·S`
- **Interest cost** = `loan · i · days/365`
- **Time Value** = `P − max(0, S − K)` (calls); `P − max(0, K − S)` (puts)
- **Standstill income** = `TVal + D − interestCost`
  - **Cash-on-cash (Simple)** = `standstillIncome / equity`
- **Exercised income** = `(K − S) + P + D − interestCost`
  - **Cash-on-cash (Simple)** = `exercisedIncome / equity`
- **Breakeven (Target)** = `S − P − D` (the price at which the position breaks even)
- **Annualized (Simple-interest mode)** = `Simple · A` (matches the screen's default)
- **IRR (XIRR)** for each case = `finance.xirr(covered_write_cashflows(...))` with
  `proceeds = K` (Exercised) or `proceeds = S` (Standstill). The Simple/Compound radio selects
  whether the displayed "Annual" column shows `Simple·A` (Simple) or the XIRR (Compound/IRR).
- **e-flag** unchanged: calls `S > K`, puts `S < K`.
- Guards: `equity > 0` and `days ≥ 1` else the row's analytics are NaN; XIRR returns NaN when
  cash flows have no sign change.

At `m = 1.0`, interestCost = 0 and equity = `S − P + c`; with `c = 0` the Standstill/Exercised
Simple and Annual values reproduce the screenshot exactly (verified for strikes 195/200/290/310).

## UI — Bloomberg replica

**Input panel** (editable, Schwab-prefilled where possible):
- Price, Margin %, Interest %, Commissions (per-share, per-contract)
- Trade date + Settle (derived), Expiration date + Settle (derived), "N Days between Settlements"
- Use Simple Interest / Use Compound Interest (radio)
- Dividend: Reinvest %, plus editable per-payment Amt and next Ex-Date
- Summary line: Standstill / Breakeven / Exercised headline figures (Exp Prc, Tot@Exp)

**Multi-level table** (hand-built HTML with `colspan` group headers):
```
| Strike | Bid | Ask | Price | T Val | Standstill | Breakeven | Exercised | Dividend |
|        |     |     |       |       | CoC | IRR  | Target|Ann| CoC | IRR  | Ex-Date|Amt|
```
- Price column highlighted yellow; `e` flag on ITM rows; amber/cyan monospace terminal theme.
- "CoC" = cash-on-cash simple; "IRR" = the annualized column (Simple·A in Simple mode, XIRR in
  Compound mode). Breakeven group = [Target price │ if-called annual], per the screen.

## Error handling

- Invalid/non-optionable ticker, no expirations, no underlying price, no options → inline amber
  message + `st.stop()` (unchanged from v1).
- Missing/var dividend data → fall back to D = 0 and an empty schedule; IRR still computes from
  premium + assignment flows; show Amt/Ex-Date as `—`.
- XIRR non-convergence → display `—` for that IRR cell; never crash.
- Schwab dividend-frequency field absent → default quarterly (4) and note it.

## Testing

- `dates.py`: settlement T+1 incl. weekend/holiday roll; the 18-Sep→21-Sep and 16-Jun→17-Jun
  cases; days-between = 96.
- `finance.py`: `xirr` known-answer cases (e.g. single −/+ pair reduces to compound annualized;
  a dated multi-flow case checked against a hand/independent computation); non-convergence → NaN.
- `dividends.py`: annual→per-payment (6.76→1.69), quarterly projection into a window, inclusion
  boundaries, reinvest growth to Tot@Exp.
- `calc.py`: re-validate **every** Standstill/Breakeven/Exercised/Annual value against the
  screenshot rows (195/200/290/310) at Margin 100%; plus Margin<100% leverage cases (interest
  reduces CoC) and an IRR sanity case.
- Offline only; live Schwab paths verified manually (the new dividend-frequency field on first run).

## Out of scope (YAGNI)

- Order entry/execution; live streaming/auto-refresh.
- Multi-leg strategies; the Commissions affect only equity/breakeven, not a separate P&L panel.
- Exact Bloomberg cosmetic chrome (function-key ribbon, window buttons) — replicate the
  calculator panel and table, not the terminal shell.
