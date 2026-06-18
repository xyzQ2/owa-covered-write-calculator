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
  next ex-date, included when in (trade-settle, expiration-settle]. **Cash-on-cash, Breakeven,
  and Simple-mode Annual use the RAW dividend** (the displayed "Tot @ Exp" = raw total, 1.69 —
  matches the screen). **The reinvest rate enters ONLY the XIRR**, where each dividend is a
  dated inflow at its ex-date plus its reinvestment growth at exit. Dividend Amt, ex-date, and
  reinvest rate are editable inputs pre-filled from Schwab.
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
  - Both legs use **T+1**: the trade settles T+1 and the assignment/exit proceeds settle on the
    same `exp_settle = T+1(expiry)` date (not T+2). `days = (exp_settle − trade_settle).days`.
  - Verified targets: settle(16-Jun-2026)=17-Jun; settle(18-Sep-2026)=21-Sep; days=96.

- **`finance.py`** (pure) — the time-value engine, no domain knowledge of options:
  - `xirr(cashflows: list[tuple[date, float]], guess=0.1) -> float` — annualized IRR solving
    Σ cfᵢ / (1+r)^(daysᵢ/365) = 0 via **bisection** on r ∈ (−0.9999, 100) (robust, no scipy).
    Returns NaN if no sign change / no convergence.
  - `covered_write_cashflows(equity, loan, interest_rate, dividends, reinvest_rate,
    trade_settle, exp_settle, proceeds) -> list[(date, amount)]` — builds the dated flows:
    `−equity` at trade_settle (the cash you actually put up — premium and the borrowed amount
    are already netted into `equity`, so they are NOT separate flows); `+amountᵢ` at each
    `ex_dateᵢ` (the dividend principal, dated at its ex-date); `+reinvestGrowthᵢ` at exp_settle
    for each dividend, where `reinvestGrowthᵢ = amountᵢ·((1+reinvest_rate)^((exp_settle −
    ex_dateᵢ)/365) − 1)` (earnings from reinvesting that dividend to exit — the **only** place
    the reinvest rate enters); and `+(proceeds − loan − accruedInterest)` at exp_settle, where
    `accruedInterest = loan·interest_rate·days/365` and `proceeds` = the gross sale value of
    the share at exit (`K` if assigned, else the unchanged stock value). Subtracting `loan` at
    exit repays the borrowed principal (never an inflow at t0 because `equity` already excluded
    it), so there is no double-count. At `m=1.0`, `loan=0`.

- **`dividends.py`** (pure) — `project_schedule(next_ex_date, per_payment, frequency,
  window_start, window_end) -> list[(date, amount)]`: ex-dates stepped **forward only** by
  12/frequency months (default quarterly) from `next_ex_date`, filtered to the half-open window
  `(window_start, window_end]`. Forward-only is complete: `next_ex_date` is by definition the
  next ex-date at/after today, and `window_start = trade_settle ≈ today+1`, so nothing earlier
  can fall in the window. `raw_total(schedule) -> float` = Σ amount (cash actually received).
  The reinvest rate is NOT applied here — reinvestment lives in the XIRR cashflow builder
  (`finance.py`). The "Tot @ Exp" figure displayed in the panel is `raw_total` (matches the
  screen's 1.69 in Simple mode).
  - Verified: IBM annual 6.76 → quarterly 1.69; one ex-date 08/10/26 in the window
    (10-Aug→21-Sep = 42 days); raw_total = 1.69.

- **`calc.py`** (EXTEND, pure) — adds the per-strike analytics using finance + dividends.
  **Binding signature:**
  ```
  compute(df, *, spot, side, days, trade_settle, exp_settle,
          div_raw, div_schedule, reinvest,           # dividends + reinvest rate
          margin, interest, commission, compound) -> DataFrame
  ```
  where `div_raw` = raw dividend sum (used by CoC/Breakeven/Simple-Annual), `div_schedule` =
  list[(ex_date, amount)] and `reinvest` = reinvest rate (both used only by the XIRR via
  `finance.covered_write_cashflows`), `commission` = `per_share + per_contract/100` (combined
  once here), `compound` = bool from the Simple/Compound radio.
  **Output columns added (ordered, the binding contract for `app.py`'s renderer):**
  `Price, TVal, Equity, StandstillCoC, StandstillAnnual, Breakeven, BreakevenAnnual,
  ExercisedCoC, ExercisedAnnual, Exercised`. `*CoC` = cash-on-cash simple period return;
  `*Annual` = the IRR column (= `Simple·A` in Simple mode, = the XIRR in Compound mode);
  `BreakevenAnnual` = `ExercisedAnnual` (per the screen). Rows with no usable price or
  `equity ≤ 0` → NaN analytics, `Exercised=False`. The dividend Ex-Date/Amt shown in the table
  come from `div_schedule` (rendered by `app.py`, not per-row columns).

- **`schwab_data.py`** (EXTEND) — `get_underlying` additionally returns `div_freq` (payments
  per year, from Schwab's dividend-frequency field; default 4) and keeps `div_amount` (annual),
  `div_ex_date` (next). `per_payment_dividend = div_amount / div_freq`. Field names verified
  against a live response on first run (frequency field name is the one unconfirmed item).

- **`app.py`** (REWORK) — input panel + grouped table; pure glue, no math.

## Calculations (per share)

Notation: `S` = Price (underlying), `K` = strike, `P` = premium received = bid (v1 rule
unchanged), `m` = Margin fraction (1.0 = 100%), `i` = Interest rate, `days` = days between
settlements, `A = 365/days`. `Dᵣ` = `div_raw`, the raw dividend cash received (from
`dividends.py`). **Commission** is combined once: `c = per_share + per_contract/100`. The
reinvest rate enters **only** the XIRR (below), never the simple/CoC path — this is what makes
the Simple-mode figures match the screen exactly (which shows raw 1.69, not a grown value).

- **Equity (net investment)** = `m·S − P + c`
- **Margin loan** = `(1 − m)·S`  •  **Interest cost** = `loan · i · days/365`
- **Time Value** = `P − max(0, S − K)` (calls); `P − max(0, K − S)` (puts)
- **Standstill income** = `TVal + Dᵣ − interestCost`
  - **Cash-on-cash (Simple)** = `standstillIncome / equity`
- **Exercised income** = `(K − S) + P + Dᵣ − interestCost`
  - **Cash-on-cash (Simple)** = `exercisedIncome / equity`
- **Breakeven (Target)** = `S − P − Dᵣ` — the raw dividend lowers the cost basis. For IBM:
  `270.49 − 77.30 − 1.69 = 191.50`, the exact screen value.
- **Annualized (Simple-interest mode)** = `Simple · A` (matches the screen's default).
- **IRR (XIRR)** for each case = `finance.xirr(covered_write_cashflows(...))` with the raw
  `div_schedule` as the interim flows and:
  - **Exercised** `proceeds = K` (assigned at the strike).
  - **Standstill** `proceeds = S − max(0, S − K) = min(S, K)` — if the stock is *unchanged* at
    expiry and finishes ITM (`S > K`), the call is still assigned, so proceeds are `K`, not `S`;
    if OTM, you keep the unchanged share worth `S`. This makes the Standstill XIRR consistent
    with the Standstill income above and is exactly why **Standstill ≡ Exercised for ITM rows**
    on the screen (e.g. K=195: both 1.81%).
  Each dividend enters the XIRR as `+amount` at its ex-date plus its reinvestment growth at
  exit (per `covered_write_cashflows`); the reinvest rate affects only this XIRR path.
  The Simple/Compound radio selects whether the displayed "Annual" column shows `Simple·A`
  (Simple mode) or the XIRR (Compound mode).
- **e-flag** unchanged: calls `S > K`, puts `S < K`.
- Guards: `equity > 0` and `days ≥ 1` else the row's analytics are NaN; XIRR returns NaN when
  the cash flows have no sign change or bisection fails to converge.

At `m = 1.0`, interestCost = 0 and equity = `S − P + c`; with `c = 0` the Standstill/Exercised
Cash-on-cash and Simple-mode Annual values reproduce the screenshot exactly (verified for
strikes 195/200/290/310). Standstill CoC and Standstill IRR are mutually consistent at every
strike under the `proceeds = min(S,K)` rule above.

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
- `finance.py`: `xirr` known-answer cases (single −/+ pair reduces to compound annualized; a
  dated multi-flow case checked against an independent computation); **a deeply-negative-IRR ITM
  case** that still has a sign change (confirm the `−0.9999` lower bound doesn't spuriously
  return NaN); non-convergence (no sign change) → NaN.
- `dividends.py`: annual→per-payment (6.76→1.69); forward-only quarterly projection into a
  window; **half-open boundary** (ex-date == window_start excluded, == window_end included);
  `raw_total` sum.
- `finance.py`: the reinvestment-growth term in `covered_write_cashflows` (each dividend = raw
  inflow at ex-date + growth at exit) is exercised by an XIRR case with a non-zero reinvest rate.
- `calc.py`: re-validate **every** Standstill CoC / Breakeven / Exercised CoC / Simple-mode
  Annual value against the screenshot rows (195/200/290/310) at Margin 100% c=0; **Standstill
  CoC ≡ Standstill IRR-consistency** for an ITM strike (the C1 regression); Margin<100% leverage
  cases (interest reduces CoC); an IRR sanity case.
- Offline only; live Schwab paths verified manually (the new dividend-frequency field on first run).

## Out of scope (YAGNI)

- Order entry/execution; live streaming/auto-refresh.
- Multi-leg strategies; the Commissions affect only equity/breakeven, not a separate P&L panel.
- Exact Bloomberg cosmetic chrome (function-key ribbon, window buttons) — replicate the
  calculator panel and table, not the terminal shell.
