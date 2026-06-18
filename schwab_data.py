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

# use the local schwab-py checkout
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
                rows.append({
                    "Strike": float(o.get("strikePrice")),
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
