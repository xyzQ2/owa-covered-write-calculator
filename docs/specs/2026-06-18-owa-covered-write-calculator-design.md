# Covered Option Write Calculator (Schwab OWA clone) — Design

**Date:** 2026-06-18
**Status:** Approved (pending spec review)
**Location:** `/Users/qboy/Downloads/hft/owa/`

## Purpose

Recreate the Bloomberg Terminal **Covered Option Write Calculator (OWA)** screen as a
local Streamlit app backed by the Charles Schwab market-data API. The user enters an
equity ticker, selects an expiration, and the app populates that expiry's option strike
ladder with covered-write return analytics (time value, standstill/static return,
breakeven, exercised/if-called return — both simple and annualized).

Reference: Bloomberg OWA screenshot (IBM US Equity, Calls, Exp 18-Sep-2026).

## Decisions (from brainstorming)

- **Form factor:** single-page **Streamlit** app.
- **Visual style:** pixel-match the Bloomberg terminal look (black background,
  amber/cyan text, dense monospace grid, yellow-highlighted price column).
- **Option side:** **Calls + Puts** toggle in the header.
- **Expirations:** ticker entry → **expiry dropdown**, default = nearest standard
  monthly expiration 30–90 days out (matching the screenshot's 18-Sep selection).
- **Auth:** credentials come from a **gitignored `owa/.env`** (loaded via
  `python-dotenv`), seeded from the existing `config.py` values, keeping `owa/`
  self-contained and the secrets out of any git repo. Keys: `api_key`, `app_secret`,
  `token_path`. `token_path` points at the **shared** token file
  `/Users/qboy/ibhft/token.json` (already gitignored there) — no separate token for `owa/`.
  An `.env.example` (no secrets) is committed to document the required keys. Rationale:
  importing the parent `config.py` would couple `owa/` to `Downloads/hft`'s path via a
  `sys.path` hack; a local gitignored `.env` mirrors the convention already used by the
  `ibhft` project and prevents accidental secret commits.
- **Exercised flag:** replicate the screenshot's `e` (estimate) marker indicating a
  strike where the option is expected to be exercised at expiration.

## Architecture

A single Streamlit app split into focused modules so the math is testable independently
of the UI and the network layer:

```
owa/
  app.py          # Streamlit UI: inputs, terminal-styled HTML table render
  schwab_data.py  # thin wrapper: auth + fetch chain, quote, dividend, expirations
  calc.py         # pure functions: time value, standstill/exercised/breakeven, simple+annual
  style.css       # Bloomberg terminal theme, injected via st.markdown
  tests/
    test_calc.py        # unit tests for calc.py (no network)
    test_flatten.py     # offline flatten test against a recorded chain JSON
    fixtures/           # recorded get_option_chain JSON fixture
  docs/specs/...   # this design doc
```

### Module responsibilities

- **`schwab_data.py`** — owns all I/O. Authenticates via
  `schwab.auth.client_from_token_file(token_path, api_key, app_secret)` using values
  loaded from the gitignored `owa/.env` (via `python-dotenv` / `os.environ`). Exposes:
  - `get_underlying(ticker) -> Underlying` — spot price, day change, plus dividend
    amount / ex-date / yield from the `get_quote` `fundamental` block.
  - `list_expirations(ticker) -> list[date]` — from `get_option_expiration_chain`,
    used to populate the dropdown; helper picks the default monthly (30–90 DTE).
  - `get_chain(ticker, side, expiry) -> DataFrame` — calls `get_option_chain` with
    `contract_type=CALL|PUT`, `from_date=expiry`, `to_date=expiry`,
    `include_underlying_quote=True`; flattens `callExpDateMap`/`putExpDateMap` (reusing
    the existing flatten pattern from `cs_cc_options.ipynb`) into one row per strike with
    columns `Strike, Bid, Ask, Mark, Last, DaysToExpiration`.
  - No business math lives here.
  - Auth uses the `.env` `app_secret` value (the legacy `config.py` also defines an
    equal `api_secret`; the Schwab client's third arg is the app secret — use `app_secret`).

- **`calc.py`** — pure, network-free functions operating on plain numbers / a DataFrame.
  Given spot `S`, strike `K`, option price `P`, dividends-before-expiry `D`, days to
  expiry `days`, and side, returns the analytic columns (formulas below). Easy to unit
  test against the screenshot. `calc.compute(df, S, D, days, side, compound)`
  takes the chain DataFrame and adds exactly these output columns (the binding contract
  for `app.py`'s renderer). (Interest % is display-only and is intentionally NOT a
  `compute` argument — see the Interest / annualization toggle section.)
  `Price, TVal, StandstillSimple, StandstillAnnual, Breakeven, ExercisedSimple,
  ExercisedAnnual, Exercised` (bool flag for the `e` marker). Rows with no usable price
  get `Price = NaN` and `NaN` analytics.

- **`app.py`** — Streamlit layout only. Ticker text input, Calls/Puts toggle, expiry
  selectbox, Interest % input, Simple/Compound toggle. Calls `schwab_data` then `calc`,
  renders the result as a hand-built HTML table (not `st.dataframe`, which cannot match
  the terminal look) with the theme from `style.css`. Caches Schwab responses with
  `st.cache_data` (short TTL) to avoid hammering the API on reruns.

## Data flow

1. User types ticker → `get_underlying(ticker)` → spot `S`, dividend `divAmount`,
   `divExDate`, `divYield`.
2. `list_expirations(ticker)` → expiry dropdown (default nearest monthly 30–90 DTE).
3. On expiry + side selection → `get_chain(ticker, side, expiry)` → strike DataFrame.
4. `calc.compute(df, S, dividends, days, side, compound)` → adds return columns.
5. `app.py` renders the terminal grid.

## Calculations

Notation: `S` = underlying spot, `K` = strike, `P` = premium received = the option **bid**
(see **Price selection** below — the *same* value shown in the Price column and used in
every formula),
`D` = dividends paid before expiration (see **Dividend handling**), `days` = calendar days
to expiry guarded as `days = max(days, 1)`, annualization factor `A = 365/days`.

The two return families follow standard OWA conventions:
- **Standstill (static)** = return if the stock is *unchanged* at expiry.
- **Exercised (if-called / if-assigned)** = return if the short option finishes in the
  money and is assigned at `K`. This is computed and displayed for **every** strike (for
  OTM strikes it is the hypothetical *maximum* return if price reaches `K`). For strikes
  already ITM at standstill it equals the Standstill return and carries the `e` flag.

### Price selection (`P`)
This is a **write** calculator — the user *sells* the option, so the premium received is
the **bid**. `P = bid` when `bid > 0`; otherwise fall back to `mark`, then `last`; if all
are null/0, display `—` and skip all return math for that row. The Price column displays
exactly this `P`, matching the screenshot where the Price column equals the Bid (e.g.
K=195 Price 77.30 = Bid 77.30) and TVal reconciles only off the bid.

### Dividend handling (`D`)
v1 assumes **at most one upcoming dividend** in the expiry window. `D = divAmount` when the
*forward* ex-date `divExDate` falls in `(today, expiry]`, else `D = 0`. The Schwab
`fundamental` field names (`divAmount`, `divExDate`, `divYield`) must be verified against a
live `get_quote` response during implementation — a wrong key silently yields `D = 0`.
Multiple dividends within the window (rare for 30–90 DTE) are a documented v1 limitation,
not handled. Puts hold no stock, so `D` does not credit put returns.

### Calls (covered call write)
- Net debit (net investment): `ND = S − P`
- **Time Value:** `TVal = P − max(0, S − K)`
- **Standstill (static) Simple:** `(TVal + D) / ND` — return if stock unchanged at expiry
- **Breakeven:** `S − P − D`
- **Exercised (if-called) Simple:** `((K − S) + P + D) / ND` — for OTM strikes (`S < K`)
  this is the max if-called return; for ITM strikes it reduces to `(TVal + D)/ND`
  (= Standstill).
- Annualization: see **Annualization** below.

### Puts (cash-secured put write)
- Net investment (cash secured): `NI = K − P`
- **Time Value:** `TVal = P − max(0, K − S)`
- **Standstill Simple:** `TVal / NI` (no dividend credit — no stock held)
- **Breakeven / if-assigned cost basis:** `K − P`
- **Exercised (if-assigned) Simple:** for a cash-secured put, expiring-worthless
  (standstill, `S > K`) and being-assigned-at-`K` coincide in premium yield, so the
  Exercised column = `P / NI`. It represents the premium yield realized whether the put
  expires worthless or is assigned exactly at `K`; the *cost basis* if assigned is the
  Breakeven `K − P`. For ITM puts (`S < K`) this row carries the `e` flag.

### Annualization
For each Simple return `r`:
- **Simple interest:** `Annual = r × A`.
- **Compound interest:** `Annual = (1 + r)^A − 1`, computed **only when `1 + r > 0`**;
  if `1 + r ≤ 0` (loss exceeding net investment), fall back to the simple-interest annual
  and mark the cell. Annual columns are suppressed (show `—`) when `days < 1`.

### Exercised flag (`e`)
A strike is marked **expected-to-be-exercised** when its short option is strictly in the
money at the standstill assumption:
- Calls: `S > K` (strict — exact ATM `S == K` is not flagged).
- Puts: `S < K` (strict).
Such rows display the `e` estimate marker on the strike (a row tag), matching the
screenshot footnote "Option will be exercised at expiration / e - Estimate".

### Interest / annualization toggle
Header inputs mirror the screenshot: **Interest %** (default 7.5, a fixed user input — not
a live risk-free-rate fetch) and a **Simple / Compound** radio that selects the
annualization mode above. The interest rate is surfaced for parity with Bloomberg's carry
assumption; the v1 return math is **premium-based** (carry cost is displayed, not
subtracted from returns) — see the Testing note on screenshot parity.

## Visual style (pixel-match)

- Black (`#000`) background; amber/orange (`#ff9900`) headers; cyan (`#33ccff`) accents.
- Dense monospace grid (e.g. `Menlo`/`Consolas`); right-aligned numeric columns.
- **Price column highlighted yellow** (background `#ffd400`, black text) like the screenshot.
- Underlying header line mimics `IBM US Equity | Calls | Exp 18-Sep-26` with red/green
  day-change tick.
- Rendered as injected CSS + an HTML `<table>` via `st.markdown(unsafe_allow_html=True)`.

## Error handling

- Invalid / non-optionable ticker → inline amber error message, no table.
- Schwab auth failure (expired token) → clear message instructing the user to refresh the
  token via the existing notebook flow; the app does not run the manual OAuth flow.
- Missing bid for a strike → apply the **Price selection** rule (bid when bid>0, else
  mark, else last, else `—` with return math skipped).
- API non-200 → surface status + message; do not crash the app.

## Testing

- `test_calc.py`: pure-function unit tests for `calc.py`. **Screenshot parity scope:** the
  IBM screenshot calibrates the **Price and Time Value** columns exactly (Price = Bid;
  K=195: Price 77.30, intrinsic 75.49 → TVal ≈ 1.81; K=200: Price 72.85 → TVal ≈ 2.05,
  implying spot S ≈ 270.5, consistent with the header). Return *percentages* are validated
  against
  **hand-computed values from this spec's premium-based formulas**, not against Bloomberg's
  carry-adjusted cells — exact return parity with Bloomberg (which may fold in its 7.5%
  carry) is explicitly NOT a v1 goal. Tests cover calls and puts, ITM/OTM, the exercised
  flag, the `days = max(days,1)` and compound `1+r ≤ 0` guards, and simple-vs-compound
  annualization. No network.
- `test_flatten`: the `callExpDateMap`/`putExpDateMap` flatten logic in `schwab_data.py`
  is unit-tested **offline** against one recorded JSON fixture of a real
  `get_option_chain` response (captured once during implementation, stored under
  `owa/tests/fixtures/`). This guards the field-rename failure mode without live calls.
- The live auth + network paths of `schwab_data.py` are exercised manually (auth + one
  ticker) since they depend on the shared token; not unit-tested with live calls.

## Out of scope (YAGNI)

- No order entry / execution.
- No live streaming or auto-refresh (manual Streamlit rerun / refresh button only).
- No historical backtest, max-pain, IRR, beta/correlation (already in `cs_cc_options.ipynb`).
- No multi-ticker watchlist; one ticker at a time.
