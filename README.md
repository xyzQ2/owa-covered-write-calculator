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
