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
- **Auth:** reuse the shared Schwab credentials (`/Users/qboy/Downloads/hft/config.py`)
  and shared token file (`/Users/qboy/ibhft/token.json`). No separate token for `owa/`.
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
  test_calc.py    # unit tests for calc.py (no network)
  docs/specs/...   # this design doc
```

### Module responsibilities

- **`schwab_data.py`** — owns all I/O. Authenticates via
  `schwab.auth.client_from_token_file(token_path, api_key, app_secret)` using values
  imported from the shared `config.py`. Exposes:
  - `get_underlying(ticker) -> Underlying` — spot price, day change, plus dividend
    amount / ex-date / yield from the `get_quote` `fundamental` block.
  - `list_expirations(ticker) -> list[date]` — from `get_option_expiration_chain`,
    used to populate the dropdown; helper picks the default monthly (30–90 DTE).
  - `get_chain(ticker, side, expiry) -> DataFrame` — calls `get_option_chain` with
    `contract_type=CALL|PUT`, `from_date=expiry`, `to_date=expiry`,
    `include_underlying_quote=True`; flattens `callExpDateMap`/`putExpDateMap` (reusing
    the existing flatten pattern from `cs_cc_options.ipynb`) into one row per strike with
    Strike, Bid, Ask, Last/Mark, DaysToExpiration.
  - No business math lives here.

- **`calc.py`** — pure, network-free functions operating on plain numbers / a DataFrame.
  Given spot `S`, strike `K`, option price `P`, dividends-before-expiry `D`, days to
  expiry `days`, and side, returns the analytic columns (formulas below). Easy to unit
  test against the screenshot.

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
4. `calc.compute(df, S, dividends, days, side, interest, compound)` → adds return columns.
5. `app.py` renders the terminal grid.

## Calculations

Notation: `S` = underlying spot, `K` = strike, `P` = option price (mid of bid/ask;
fall back to mark/last if a side is missing), `D` = dividends paid before expiration
(divAmount if its ex-date falls on/before expiry, else 0), `days` = calendar days to
expiry, annualization factor `A = 365/days`.

### Calls (covered call write)
- Net debit (net investment): `ND = S − P`
- **Time Value:** `TVal = P − max(0, S − K)`
- **Standstill (static) Simple:** `(TVal + D) / ND` — return if stock unchanged at expiry
- **Standstill Annual:** simple-interest `Simple × A`; compound `(1 + Simple)^A − 1`
- **Breakeven:** `S − P − D`
- **Exercised (if-called) Simple:** `((K − S) + P + D) / ND`
- **Exercised Annual:** `Simple × A` (or compound as above)

### Puts (cash-secured put write)
- Net investment (cash secured): `NI = K − P`
- **Time Value:** `TVal = P − max(0, K − S)`
- **Standstill Simple:** `(TVal) / NI` (no dividend credit — no stock held)
- **Breakeven:** `K − P`
- **Exercised (if-assigned) Simple:** assigned the stock at `K`; return = `(P) / NI`
  evaluated at standstill; the if-assigned cost basis is `K − P`.
- Annualization identical to calls.

### Exercised flag (`e`)
A strike is marked **expected-to-be-exercised** when it is in the money for the writer's
short option at the standstill assumption:
- Calls: `S ≥ K` (ITM call → assigned).
- Puts: `S ≤ K` (ITM put → assigned).
Such rows display the `e` estimate marker next to the exercised return, matching the
screenshot footnote "Option will be exercised at expiration / e - Estimate".

### Interest / annualization toggle
Header inputs mirror the screenshot: **Interest %** (default 7.5) and a
**Simple / Compound** radio. Simple uses `× A`; Compound uses `(1 + r)^A − 1`. The
interest rate is surfaced for parity with Bloomberg's carry assumption; the v1 return
math is premium-based (carry cost is displayed, not subtracted), keeping formulas
auditable against the screenshot.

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
- Missing bid/ask for a strike → fall back to mark, then last; if all null, show `—` and
  skip return math for that row.
- API non-200 → surface status + message; do not crash the app.

## Testing

- `test_calc.py`: pure-function unit tests for `calc.py`, validated against the
  screenshot's IBM numbers (e.g. K=195: Price 77.30, TVal ≈ 1.81, Standstill simple
  ≈ 6.89%; K=200: Price 72.85, TVal ≈ 2.05). Covers calls and puts, ITM/OTM, the
  exercised flag, and simple-vs-compound annualization. No network.
- `schwab_data.py` is exercised manually against the live API (auth + one ticker) since it
  depends on the shared token; not unit-tested with live calls.

## Out of scope (YAGNI)

- No order entry / execution.
- No live streaming or auto-refresh (manual Streamlit rerun / refresh button only).
- No historical backtest, max-pain, IRR, beta/correlation (already in `cs_cc_options.ipynb`).
- No multi-ticker watchlist; one ticker at a time.
