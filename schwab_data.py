"""All Schwab I/O for the OWA calculator: auth + chain/quote/expiration fetch + flatten.

Credentials load from a gitignored .env (api_key, app_secret, token_path).
No business math lives here.
"""
from __future__ import annotations

import os
import sys
import pathlib
import datetime as dt

import pandas as pd
from dotenv import load_dotenv

load_dotenv(pathlib.Path(__file__).resolve().parent / ".env")

# Fallback: add the local schwab-py checkout to sys.path only when schwab-py is not
# already installed as a package (e.g. editable install or pip install schwab-py).
try:
    import schwab  # noqa: F401 — already installed, nothing to do
except ImportError:
    _SCHWAB_LIB = pathlib.Path(__file__).resolve().parent.parent / "api-schwab-py"
    if _SCHWAB_LIB.exists() and str(_SCHWAB_LIB) not in sys.path:
        sys.path.insert(0, str(_SCHWAB_LIB))


def flatten_chain(chain: dict, side: str) -> pd.DataFrame:
    """Flatten a Schwab option-chain JSON into one row per strike.

    Returns columns: Strike, Bid, Ask, Mark, Last, DaysToExpiration, Symbol,
    Description, sorted ascending by Strike.
    """
    key = "callExpDateMap" if side == "call" else "putExpDateMap"
    rows = []
    for _exp, strikes in (chain.get(key) or {}).items():
        for _strike, options in strikes.items():
            for o in options:
                sp = o.get("strikePrice")
                if sp is None:
                    continue
                rows.append({
                    "Strike": float(sp),
                    "Bid": o.get("bid"),
                    "Ask": o.get("ask"),
                    "Mark": o.get("mark"),
                    "Last": o.get("last"),
                    "DaysToExpiration": o.get("daysToExpiration"),
                    "Symbol": o.get("symbol"),
                    "Description": o.get("description"),
                })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Strike").reset_index(drop=True)
    return df


def _client():
    from schwab import auth
    api_key = os.environ["api_key"]
    app_secret = os.environ["app_secret"]
    token_path = os.environ["token_path"]
    return auth.client_from_token_file(token_path, api_key, app_secret)


def _is_monthly(d: dt.date) -> bool:
    """Standard monthly expirations fall on the 3rd Friday (weekday 4, day 15-21)."""
    return d.weekday() == 4 and 15 <= d.day <= 21


def _next_monthly(expirations: list[dt.date]) -> dt.date | None:
    """Default selection: the nearest standard *monthly* (3rd-Friday) expiration in the
    30-90 DTE window; fall back to the nearest 30-90 DTE expiry of any kind; then the
    nearest future expiry."""
    today = dt.date.today()
    future = sorted(e for e in expirations if e >= today)
    window = [e for e in future if 30 <= (e - today).days <= 90]
    monthly_window = [e for e in window if _is_monthly(e)]
    if monthly_window:
        return monthly_window[0]
    if window:
        return window[0]
    return future[0] if future else None


def list_expirations(ticker: str) -> list[dt.date]:
    # Field names (expirationList / expirationDate) verified live against Schwab 2026-06.
    c = _client()
    r = c.get_option_expiration_chain(ticker)
    r.raise_for_status()
    data = r.json()
    out = []
    for item in data.get("expirationList", []):
        try:
            out.append(dt.date.fromisoformat(item["expirationDate"]))
        except (KeyError, ValueError):
            continue
    return sorted(set(out))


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
    div_freq = fund.get("divFreq") or 4          # default quarterly if missing/zero (field verified live 2026-06)
    per_payment = div_amount / div_freq           # div_freq is >= 1 by the 'or 4' above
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


def dividends_before(div_amount: float, div_ex_date, expiry: dt.date) -> float:
    """D for the formulas: the dividend if its forward ex-date is in (today, expiry]."""
    today = dt.date.today()
    if div_ex_date and today < div_ex_date <= expiry:
        return float(div_amount or 0.0)
    return 0.0


def get_chain(ticker: str, side: str, expiry: dt.date) -> pd.DataFrame:
    from schwab.client import Client
    c = _client()
    ctype = Client.Options.ContractType.CALL if side == "call" else Client.Options.ContractType.PUT
    r = c.get_option_chain(
        ticker, contract_type=ctype,
        from_date=expiry, to_date=expiry,
        include_underlying_quote=True,
    )
    r.raise_for_status()
    return flatten_chain(r.json(), side)
