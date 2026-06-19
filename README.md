# OWA — Covered Option Write Calculator

Streamlit clone of the Bloomberg Covered Option Write Calculator, backed by the Schwab API.

> **Proprietary — All Rights Reserved.** This is private, closed-source software. No license
> to use, copy, modify, or distribute is granted. See [`LICENSE`](LICENSE).

## Setup
1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in `api_key`, `app_secret`, `token_path`
   (the token is shared with the ibhft project at `~/ibhft/token.json`).

## Run
`streamlit run app.py`

## Test
`pytest -q`

## Bloomberg Mode (v2)

The calculator replicates the Bloomberg Covered Option Write (OWA) screen with full
dividend, leverage, and IRR support.

### Input Panel

| Input | Description |
|-------|-------------|
| **Price** | Underlying spot (prefilled from live quote) |
| **Margin %** | Capital ratio: 100% = fully funded; 50% = 2x leverage |
| **Interest %** | Margin loan rate (default 7.34%) |
| **Comm / Share** | Per-share commission cost |
| **Comm / Contract** | Per-contract commission (divided by 100 to get per-share) |
| **Trade** | Trade date; T+1 settlement computed automatically |
| **Dividend Reinvest %** | Rate at which received dividends are reinvested to expiry |
| **Dividend Amt** | Per-payment dividend amount (prefilled from `per_payment = divAmount/divFreq`) |
| **Use Compound Interest (IRR)** | Toggle Simple annualization ↔ dated-cashflow XIRR |

### Returns: CoC vs IRR

- **CoC (cash-on-cash)**: simple period return = income / equity at risk. Not annualized.
- **Annual (Simple mode)**: CoC × 365/days. Fast, no iteration.
- **IRR (Compound mode)**: bisection XIRR over dated cash flows (trade settle, dividend
  ex-dates, expiry settle). Slightly higher than simple for positive returns over sub-year
  horizons. Toggle does not affect CoC.

### Multi-Level Table Groups

| Group | Columns | Meaning |
|-------|---------|---------|
| Standstill | CoC, Annual/IRR | Option expires worthless; you keep the premium + dividend |
| Breakeven | Target, Annual/IRR | Price level at which net P&L = 0 |
| Exercised | CoC, Annual/IRR | Option is assigned; stock called away at strike |
| Dividend | Ex-Date, Amt | Next ex-date and per-payment amount |

Rows where exercise is expected at expiry are flagged with a trailing `e`.

### Regression Oracles (screenshot-verified)

IBM, S=270.49, Trade settle 17-Jun-2026, Exp settle 21-Sep-2026, days=96,
dividend ex 10-Aug-2026 amount 1.69, reinvest 3.67%, Margin 100%, Comm 0:

| Strike | CoC Std | Ann Std | Breakeven | CoC Exer | Ann Exer |
|--------|---------|---------|-----------|----------|----------|
| 195 | 1.81% | 6.89% | 191.50 | 1.81% | 6.89% |
| 200 | 2.05% | 7.79% | 195.95 | 2.05% | 7.79% |
| 290 | 7.42% | 28.19% | 251.70 | 15.12% | 57.47% |
| 310 | 4.99% | 18.98% | 257.55 | 20.23% | 76.92% |

These rows are regression-tested in `tests/test_calc.py`.

## Verified

- `pytest -q` passes 49 tests (dates, finance, dividends, calc, flatten, underlying_div) with zero network calls.
- `streamlit run app.py` renders the Bloomberg-style terminal table for a live ticker (IBM default).
  The app serves HTTP 200 and starts clean with no tracebacks.
- Headless boot test: `python -m streamlit run app.py --server.headless true --server.port 8773`
  confirmed HTTP 200 on startup (v2 Bloomberg mode).
- Schwab `get_quote` `fundamental` field names (`divAmount`, `divExDate`, `divFreq`) verified
  for a real IBM quote — dividend data populates as expected.
- Schwab `get_option_expiration_chain` uses `expirationList`/`expirationDate` keys — verified
  expiry dropdown populates non-empty for IBM.
