# OWA — Covered Option Write Calculator

Streamlit clone of the Bloomberg Covered Option Write Calculator, backed by the Schwab API.

## Setup
1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in `api_key`, `app_secret`, `token_path`
   (the token is shared with the ibhft project at `/Users/qboy/ibhft/token.json`).

## Run
`streamlit run app.py`

## Test
`pytest -q`

## Verified

- `pytest -q` passes 23 tests (all `test_calc.py` and `test_flatten.py`) with zero network calls.
- `streamlit run app.py` renders the Bloomberg-style terminal table for a live ticker (IBM default).
  The app serves HTTP 200 and starts clean with no tracebacks.
- Headless boot test: `python -m streamlit run app.py --server.headless true --server.port 8765`
  confirmed HTTP 200 on startup.
- Schwab `get_quote` `fundamental` field names (`divAmount`, `divExDate`) verified correct
  for a real IBM quote — dividend data populates as expected.
- Schwab `get_option_expiration_chain` uses `expirationList`/`expirationDate` keys — verified
  expiry dropdown populates non-empty for IBM.
