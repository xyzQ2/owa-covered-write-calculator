# Covered Option Write Calculator (Schwab OWA clone) Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Streamlit app where the user enters an equity ticker, picks an expiration, and sees that expiry's option strike ladder with covered-write return analytics, styled to pixel-match the Bloomberg Covered Option Write Calculator.

**Architecture:** Three focused modules — `calc.py` (pure, network-free return math), `schwab_data.py` (all Schwab I/O: auth + chain/quote/expiration fetch + flatten), `app.py` (Streamlit UI rendering a hand-built terminal-styled HTML table). Credentials load from a gitignored `.env`. Pure math is TDD'd against the screenshot; flatten is TDD'd against a recorded JSON fixture; the live network path is verified manually.

**Tech Stack:** Python 3, Streamlit, `schwab-py` (already vendored at `/Users/qboy/Downloads/hft/api-schwab-py`), pandas, python-dotenv, pytest.

**Spec:** `docs/specs/2026-06-18-owa-covered-write-calculator-design.md`

**Working directory for all paths below:** `/Users/qboy/Downloads/hft/owa/`

---

## Chunk 1: Scaffold + pure calculation engine

### Task 1: Project scaffold and dependencies

**Files:**
- Create: `requirements.txt`
- Create: `owa/__init__.py` (empty — makes `owa` importable as a package for tests)
- Create: `tests/__init__.py` (empty)
- Create: `README.md`
- Already exist: `.env`, `.env.example`, `.gitignore`

Note: the application modules live at the repo root (`calc.py`, `schwab_data.py`, `app.py`)
and are imported in tests as top-level modules (`import calc`). The `owa/__init__.py` /
`tests/__init__.py` files only mark the tests package; pytest is run from the repo root so
root-level modules are importable. (Do NOT create a nested `owa/owa/` source dir.)

- [ ] **Step 1: Create `requirements.txt`**

```
streamlit>=1.33
pandas>=2.0
python-dotenv>=1.0
pytest>=8.0
# schwab-py 1.5.x is REQUIRED: the shared token.json (written by ibhft's schwab-py 1.5.1)
# uses a {"creation_timestamp":..,"token":{..}} wrapper the vendored alpha (../api-schwab-py,
# 0.0.0a29) cannot parse. Pulls runtime deps (authlib, httpx, python-dateutil, websockets,
# prompt_toolkit). The sys.path shim in schwab_data.py is only a fallback when schwab isn't
# already importable, so the pip package always wins.
schwab-py>=1.5.1
```

- [ ] **Step 2: Create empty package markers and a stub README**

```bash
mkdir -p tests/fixtures
touch tests/__init__.py
```

`README.md`:
```markdown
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
```

- [ ] **Step 3: Create a virtualenv and install deps (verification)**

Run:
```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```
Expected: installs Streamlit, pandas, python-dotenv, pytest, **and** the editable
`../api-schwab-py` together with its runtime deps (authlib, httpx, python-dateutil,
websockets, prompt_toolkit) without error. Verify with:
`python3 -c "from schwab import auth; print('schwab import ok')"` → prints `schwab import ok`.
(The `sys.path` shim in `schwab_data.py` stays as a fallback for environments where the
editable install is skipped, but the deps must be installed for the live path to work.)

- [ ] **Step 4: Commit**

```bash
git add requirements.txt tests/__init__.py README.md
git commit -m "chore: scaffold owa project (deps, package markers, readme)"
```

---

### Task 2: `calc.py` — option price selection

**Files:**
- Create: `calc.py`
- Test: `tests/test_calc.py`

- [ ] **Step 1: Write the failing test**

`tests/test_calc.py`:
```python
import math
import calc


def test_price_uses_bid_when_present():
    # write calculator: premium received is the bid
    assert calc.write_price(bid=77.30, ask=80.45, mark=78.0, last=79.0) == 77.30


def test_price_falls_back_to_mark_then_last():
    assert calc.write_price(bid=0, ask=80.45, mark=78.0, last=79.0) == 78.0
    assert calc.write_price(bid=0, ask=0, mark=0, last=79.0) == 79.0


def test_price_nan_when_all_missing():
    assert math.isnan(calc.write_price(bid=0, ask=0, mark=0, last=0))
    assert math.isnan(calc.write_price(bid=None, ask=None, mark=None, last=None))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_calc.py -q`
Expected: FAIL with `AttributeError: module 'calc' has no attribute 'write_price'` (or ModuleNotFoundError).

- [ ] **Step 3: Write minimal implementation**

`calc.py`:
```python
"""Pure, network-free covered-write return math for the OWA calculator.

This is a WRITE calculator: the user sells the option, so the premium received
is the bid (with fallbacks). All functions here are deterministic and take plain
numbers / a DataFrame — no I/O.
"""
from __future__ import annotations

import math


def _num(x) -> float:
    """Coerce to float, treating None/blank as NaN."""
    if x is None:
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def write_price(bid, ask, mark, last) -> float:
    """Premium received when writing: bid if > 0, else mark, else last, else NaN.

    ``ask`` is accepted for signature symmetry but unused (you receive the bid
    when selling).
    """
    b, m, l = _num(bid), _num(mark), _num(last)
    if b > 0:
        return b
    if m > 0:
        return m
    if l > 0:
        return l
    return math.nan
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_calc.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add calc.py tests/test_calc.py
git commit -m "feat(calc): write_price selects bid with mark/last fallback"
```

---

### Task 3: `calc.py` — time value (calls and puts)

**Files:**
- Modify: `calc.py`
- Test: `tests/test_calc.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_calc.py`:
```python
def test_time_value_call_itm():
    # screenshot: S~270.49, K=195, P(bid)=77.30 -> intrinsic 75.49 -> TVal ~1.81
    tv = calc.time_value(price=77.30, spot=270.49, strike=195.0, side="call")
    assert round(tv, 2) == 1.81


def test_time_value_call_otm_is_full_premium():
    tv = calc.time_value(price=2.50, spot=100.0, strike=110.0, side="call")
    assert tv == 2.50  # no intrinsic when OTM


def test_time_value_put_itm():
    # put intrinsic = max(0, K - S)
    tv = calc.time_value(price=6.00, spot=95.0, strike=100.0, side="put")
    assert round(tv, 2) == 1.00  # intrinsic 5 -> tv 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_calc.py -q`
Expected: FAIL — `time_value` not defined.

- [ ] **Step 3: Write minimal implementation**

Append to `calc.py`:
```python
def _intrinsic(spot: float, strike: float, side: str) -> float:
    if side == "call":
        return max(0.0, spot - strike)
    return max(0.0, strike - spot)


def time_value(price: float, spot: float, strike: float, side: str) -> float:
    """Option time value = price - intrinsic value, by side."""
    return _num(price) - _intrinsic(_num(spot), _num(strike), side)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_calc.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add calc.py tests/test_calc.py
git commit -m "feat(calc): time_value for calls and puts"
```

---

### Task 4: `calc.py` — annualization (simple/compound, guards)

**Files:**
- Modify: `calc.py`
- Test: `tests/test_calc.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_calc.py`:
```python
def test_annualize_simple():
    # 5% over ~73 days, simple: 0.05 * 365/73 = 0.25
    assert round(calc.annualize(0.05, days=73, compound=False), 4) == 0.25


def test_annualize_compound():
    val = calc.annualize(0.05, days=73, compound=True)
    # (1.05)^(365/73) - 1 = 1.05^5 - 1 = 0.27628...
    assert round(val, 4) == 0.2763


def test_annualize_days_guard():
    # days < 1 collapses to 1 -> A=365, simple stays finite (no div-by-zero)
    assert calc.annualize(0.01, days=0, compound=False) == round(0.01 * 365, 10)


def test_annualize_compound_negative_base_falls_back_to_simple():
    # 1 + r <= 0 -> cannot raise to fractional power; fall back to simple annual
    r = -1.5
    assert calc.annualize(r, days=73, compound=True) == calc.annualize(r, days=73, compound=False)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_calc.py -q`
Expected: FAIL — `annualize` not defined.

- [ ] **Step 3: Write minimal implementation**

Append to `calc.py`:
```python
def annualize(simple: float, days: int, compound: bool) -> float:
    """Annualize a simple-period return.

    days is guarded to >= 1 to avoid divide-by-zero. Compound uses
    (1 + r)^A - 1 only when 1 + r > 0; otherwise falls back to simple annual.
    """
    r = _num(simple)
    a = 365.0 / max(int(days), 1)
    if compound and (1.0 + r) > 0:
        return (1.0 + r) ** a - 1.0
    return r * a
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_calc.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add calc.py tests/test_calc.py
git commit -m "feat(calc): annualize with days guard and compound fallback"
```

---

### Task 5: `calc.py` — `compute` over a DataFrame (the binding contract)

**Files:**
- Modify: `calc.py`
- Test: `tests/test_calc.py`

`compute` adds exactly these columns: `Price, TVal, StandstillSimple, StandstillAnnual,
Breakeven, ExercisedSimple, ExercisedAnnual, Exercised` (the last a bool `e`-flag).
Rows with no usable price get `Price = NaN` and `NaN` analytics, `Exercised = False`.

**Deliberate deviation from the spec's `compute(df, S, D, days, side, interest, compound)`
signature:** the `interest` parameter is intentionally **omitted** from `compute`. Per spec
lines 153–155 the v1 return math is premium-based and the interest rate is *displayed only*
(not subtracted from returns), so it has no role inside `compute`. `app.py` collects Interest %
purely for the header/parity display. Signature here is `compute(df, spot, dividends, days,
side, compound)`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_calc.py`:
```python
import pandas as pd


def _chain():
    # two call strikes around spot ~270.49
    return pd.DataFrame(
        [
            {"Strike": 195.0, "Bid": 77.30, "Ask": 80.45, "Mark": 78.0, "Last": 79.0},
            {"Strike": 280.0, "Bid": 3.00, "Ask": 3.40, "Mark": 3.2, "Last": 3.1},
            {"Strike": 300.0, "Bid": 0.0, "Ask": 0.0, "Mark": 0.0, "Last": 0.0},  # no price
        ]
    )


def test_compute_call_columns_and_values():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    expected = {"Price", "TVal", "StandstillSimple", "StandstillAnnual",
                "Breakeven", "ExercisedSimple", "ExercisedAnnual", "Exercised"}
    assert expected.issubset(out.columns)

    itm = out.loc[out["Strike"] == 195.0].iloc[0]
    assert itm["Price"] == 77.30
    assert round(itm["TVal"], 2) == 1.81
    # ND = S - P = 270.49 - 77.30 = 193.19 ; standstill = (TVal + 0)/ND
    assert round(itm["StandstillSimple"], 5) == round(1.81 / 193.19, 5)
    # Breakeven = S - P - D
    assert round(itm["Breakeven"], 2) == round(270.49 - 77.30, 2)
    assert bool(itm["Exercised"]) is True  # S > K -> will be called


def test_compute_otm_call_not_exercised():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    otm = out.loc[out["Strike"] == 280.0].iloc[0]
    assert bool(otm["Exercised"]) is False  # S < K
    # Exercised (if-called) Simple = ((K - S) + P + D)/ND
    nd = 270.49 - 3.00
    assert round(otm["ExercisedSimple"], 5) == round(((280.0 - 270.49) + 3.00) / nd, 5)


def test_compute_no_price_row_is_nan():
    out = calc.compute(_chain(), spot=270.49, dividends=0.0, days=96,
                       side="call", compound=False)
    dead = out.loc[out["Strike"] == 300.0].iloc[0]
    assert math.isnan(dead["Price"])
    assert math.isnan(dead["StandstillSimple"])
    assert bool(dead["Exercised"]) is False


def test_compute_put_side():
    df = pd.DataFrame([{"Strike": 100.0, "Bid": 6.0, "Ask": 6.4, "Mark": 6.2, "Last": 6.1}])
    out = calc.compute(df, spot=95.0, dividends=0.0, days=30, side="put", compound=False)
    row = out.iloc[0]
    ni = 100.0 - 6.0  # K - P
    assert round(row["TVal"], 2) == 1.00
    assert round(row["StandstillSimple"], 5) == round(1.00 / ni, 5)
    assert round(row["Breakeven"], 2) == 94.00  # K - P
    assert round(row["ExercisedSimple"], 5) == round(6.0 / ni, 5)
    assert bool(row["Exercised"]) is True  # S < K -> assigned
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_calc.py -q`
Expected: FAIL — `compute` not defined.

- [ ] **Step 3: Write minimal implementation**

Append to `calc.py`:
```python
import pandas as pd


def compute(df: "pd.DataFrame", spot: float, dividends: float, days: int,
            side: str, compound: bool) -> "pd.DataFrame":
    """Add covered-write analytic columns to a chain DataFrame.

    Input columns required: Strike, Bid, Ask, Mark, Last.
    Output columns added: Price, TVal, StandstillSimple, StandstillAnnual,
    Breakeven, ExercisedSimple, ExercisedAnnual, Exercised (bool e-flag).
    """
    S = _num(spot)
    D = _num(dividends)
    out = df.copy()

    rows = []
    for _, r in out.iterrows():
        K = _num(r["Strike"])
        P = write_price(r.get("Bid"), r.get("Ask"), r.get("Mark"), r.get("Last"))

        rec = {
            "Price": P, "TVal": math.nan,
            "StandstillSimple": math.nan, "StandstillAnnual": math.nan,
            "Breakeven": math.nan,
            "ExercisedSimple": math.nan, "ExercisedAnnual": math.nan,
            "Exercised": False,
        }

        if not math.isnan(P):
            tv = time_value(P, S, K, side)
            rec["TVal"] = tv
            if side == "call":
                nd = S - P  # net debit
                rec["Exercised"] = S > K
                if nd > 0:
                    ss = (tv + D) / nd
                    ex = ((K - S) + P + D) / nd
                    rec["Breakeven"] = S - P - D
                    rec["StandstillSimple"] = ss
                    rec["ExercisedSimple"] = ex
                    rec["StandstillAnnual"] = annualize(ss, days, compound)
                    rec["ExercisedAnnual"] = annualize(ex, days, compound)
            else:  # put
                ni = K - P  # cash secured
                rec["Exercised"] = S < K
                if ni > 0:
                    ss = tv / ni
                    ex = P / ni
                    rec["Breakeven"] = K - P
                    rec["StandstillSimple"] = ss
                    rec["ExercisedSimple"] = ex
                    rec["StandstillAnnual"] = annualize(ss, days, compound)
                    rec["ExercisedAnnual"] = annualize(ex, days, compound)
        rows.append(rec)

    for col in ["Price", "TVal", "StandstillSimple", "StandstillAnnual",
                "Breakeven", "ExercisedSimple", "ExercisedAnnual", "Exercised"]:
        out[col] = [row[col] for row in rows]
    return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_calc.py -q`
Expected: PASS (all calc tests).

- [ ] **Step 5: Commit**

```bash
git add calc.py tests/test_calc.py
git commit -m "feat(calc): compute write analytics over chain DataFrame"
```

---

## Chunk 2: Schwab data layer

### Task 6: `schwab_data.py` — flatten an option-chain response (offline, fixture-tested)

**Files:**
- Create: `schwab_data.py`
- Create: `tests/fixtures/sample_chain.json` (hand-built minimal fixture matching Schwab's shape)
- Test: `tests/test_flatten.py`

The Schwab `get_option_chain` JSON shape (per `cs_cc_options.ipynb` and the API): a top-level
object with `callExpDateMap` / `putExpDateMap`, each `{ "YYYY-MM-DD:DTE": { "STRIKE": [ {option} ] } }`.
Each option dict has `bid`, `ask`, `mark`, `last`, `strikePrice`, `daysToExpiration`, `symbol`, `description`.

- [ ] **Step 1: Create the fixture**

`tests/fixtures/sample_chain.json`:
```json
{
  "symbol": "IBM",
  "underlyingPrice": 270.49,
  "callExpDateMap": {
    "2026-09-18:96": {
      "195.0": [
        {"symbol": "IBM 260918C00195000", "description": "IBM Sep 18 2026 195 Call",
         "bid": 77.30, "ask": 80.45, "mark": 78.0, "last": 79.0,
         "strikePrice": 195.0, "daysToExpiration": 96}
      ],
      "280.0": [
        {"symbol": "IBM 260918C00280000", "description": "IBM Sep 18 2026 280 Call",
         "bid": 3.00, "ask": 3.40, "mark": 3.20, "last": 3.10,
         "strikePrice": 280.0, "daysToExpiration": 96}
      ]
    }
  },
  "putExpDateMap": {
    "2026-09-18:96": {
      "260.0": [
        {"symbol": "IBM 260918P00260000", "description": "IBM Sep 18 2026 260 Put",
         "bid": 5.10, "ask": 5.50, "mark": 5.30, "last": 5.20,
         "strikePrice": 260.0, "daysToExpiration": 96}
      ]
    }
  }
}
```

- [ ] **Step 2: Write the failing test**

`tests/test_flatten.py`:
```python
import json
import pathlib
import schwab_data

FIX = pathlib.Path(__file__).parent / "fixtures" / "sample_chain.json"


def _load():
    return json.loads(FIX.read_text())


def test_flatten_calls():
    df = schwab_data.flatten_chain(_load(), side="call")
    assert list(df["Strike"]) == [195.0, 280.0]
    row = df.loc[df["Strike"] == 195.0].iloc[0]
    assert row["Bid"] == 77.30
    assert row["Ask"] == 80.45
    assert row["Mark"] == 78.0
    assert row["Last"] == 79.0
    assert row["DaysToExpiration"] == 96


def test_flatten_puts():
    df = schwab_data.flatten_chain(_load(), side="put")
    assert list(df["Strike"]) == [260.0]


def test_flatten_sorted_by_strike():
    df = schwab_data.flatten_chain(_load(), side="call")
    assert list(df["Strike"]) == sorted(df["Strike"])
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_flatten.py -q`
Expected: FAIL — `flatten_chain` not defined.

- [ ] **Step 4: Write minimal implementation**

`schwab_data.py`:
```python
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
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_flatten.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add schwab_data.py tests/test_flatten.py tests/fixtures/sample_chain.json
git commit -m "feat(data): flatten_chain with offline fixture test"
```

---

### Task 7: `schwab_data.py` — auth + live fetch wrappers (manual verification)

**Files:**
- Modify: `schwab_data.py`

These touch the network/token, so they are verified manually (one live call), not unit-tested.

- [ ] **Step 1: Add env loading + client + fetch helpers**

Append to `schwab_data.py`:
```python
from dotenv import load_dotenv

load_dotenv(pathlib.Path(__file__).resolve().parent / ".env")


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
    # NOTE: verify the response field names (expirationList / expirationDate) against a real
    # get_option_expiration_chain response on the first live run — a wrong key silently yields
    # an empty list and an empty expiry dropdown.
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


def get_underlying(ticker: str) -> dict:
    """Spot price, day change, and dividend info from the quote fundamental block.

    NOTE: verify the fundamental field names (divAmount/divExDate/divYield) against a
    real response the first time this runs; a wrong key silently yields 0 dividend.
    """
    c = _client()
    r = c.get_quote(ticker)
    r.raise_for_status()
    payload = r.json().get(ticker, {})
    quote = payload.get("quote", {})
    fund = payload.get("fundamental", {})
    spot = quote.get("lastPrice") or quote.get("mark") or quote.get("closePrice")
    ex = fund.get("divExDate")
    ex_date = None
    if ex:
        try:
            ex_date = dt.date.fromisoformat(str(ex)[:10])
        except ValueError:
            ex_date = None
    return {
        "spot": float(spot) if spot is not None else None,
        "net_change": quote.get("netChange"),
        "div_amount": fund.get("divAmount") or 0.0,
        "div_ex_date": ex_date,
        "div_yield": fund.get("divYield"),
    }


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
```

- [ ] **Step 2: Manual live verification (requires valid shared token)**

Run:
```bash
source .venv/bin/activate
python3 -c "
import schwab_data as s, datetime as dt
exps = s.list_expirations('IBM'); print('expirations:', exps[:3], '...')
d = s._next_monthly(exps); print('default expiry:', d)
u = s.get_underlying('IBM'); print('underlying:', u)
df = s.get_chain('IBM', 'call', d); print(df.head()[['Strike','Bid','Ask','Mark','Last']])
"
```
Expected: prints a non-empty list of expiration dates, a default monthly date (a 3rd Friday),
an underlying dict with a non-None `spot` and a sensible `div_amount`, and a few option rows
with numeric Bid/Ask.
- If the expirations list is **empty**, inspect the raw `get_option_expiration_chain` JSON and
  fix the `expirationList`/`expirationDate` keys per the NOTE in `list_expirations`.
- If `div_amount` is 0 for a known dividend payer, inspect the raw `fundamental` block and fix
  the field names per the NOTE in `get_underlying` before proceeding.

- [ ] **Step 3: Commit**

```bash
git add schwab_data.py
git commit -m "feat(data): env auth + live expiration/quote/chain fetch helpers"
```

---

## Chunk 3: Streamlit terminal UI

### Task 8: Terminal theme stylesheet

**Files:**
- Create: `style.css`

- [ ] **Step 1: Create `style.css`**

Store the raw CSS below (no `<style>` tags — `app.py` wraps it when injecting):

```css
/* Bloomberg-terminal theme for the OWA table */
.owa-wrap { background:#000; padding:8px 10px; font-family: Menlo, Consolas, monospace; }
.owa-head { color:#ff9900; font-weight:700; letter-spacing:.5px; margin-bottom:4px; }
.owa-head .sym { color:#ffffff; }
.owa-up { color:#33ff66; } .owa-down { color:#ff4d4d; }
table.owa { border-collapse:collapse; width:100%; color:#ff9900; font-size:13px; }
table.owa th { color:#33ccff; text-align:right; padding:2px 8px; border-bottom:1px solid #333;
  white-space:nowrap; }
table.owa td { text-align:right; padding:1px 8px; border-bottom:1px solid #111; white-space:nowrap; }
table.owa td.strike { color:#ffffff; text-align:left; }
table.owa td.price { background:#ffd400; color:#000; font-weight:700; } /* yellow Price col */
table.owa tr.exercised td.strike::after { content:" e"; color:#33ccff; font-size:10px; }
.owa-foot { color:#888; font-size:11px; margin-top:6px; }
/* tighten default Streamlit chrome so it reads like a terminal */
.block-container { padding-top:1.5rem; }
```

- [ ] **Step 2: Commit**

```bash
git add style.css
git commit -m "style: bloomberg terminal theme for owa table"
```

---

### Task 9: `app.py` — Streamlit UI assembling everything

**Files:**
- Create: `app.py`

`app.py` is UI glue only; all math is in `calc`, all I/O in `schwab_data`. It renders a
hand-built HTML table (not `st.dataframe`) so the terminal look can be matched exactly.

- [ ] **Step 1: Write `app.py`**

```python
"""OWA — Covered Option Write Calculator (Streamlit UI).

UI glue only: inputs -> schwab_data (I/O) -> calc (math) -> terminal-styled HTML table.
"""
import math
import pathlib
import datetime as dt

import pandas as pd
import streamlit as st

import schwab_data
import calc

st.set_page_config(page_title="OWA — Covered Write Calculator", layout="wide")

_CSS = (pathlib.Path(__file__).parent / "style.css").read_text()
st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def _expirations(ticker: str):
    return schwab_data.list_expirations(ticker)


@st.cache_data(ttl=30)
def _underlying(ticker: str):
    return schwab_data.get_underlying(ticker)


@st.cache_data(ttl=30)
def _chain(ticker: str, side: str, expiry: dt.date):
    return schwab_data.get_chain(ticker, side, expiry)


def _fmt(x, pct=False, dp=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x*100:.2f}%" if pct else f"{x:.{dp}f}"


# ---- Inputs -------------------------------------------------------------
c1, c2, c3, c4, c5 = st.columns([2, 1, 2, 1, 1])
ticker = c1.text_input("Security", value="IBM").strip().upper()
side = c2.radio("Side", ["call", "put"], horizontal=True,
                format_func=lambda s: "Calls" if s == "call" else "Puts")
compound = c4.toggle("Compound", value=False)
c5.number_input("Interest %", value=7.5, step=0.25, key="interest")  # displayed for parity

if not ticker:
    st.stop()

try:
    exps = _expirations(ticker)
except Exception as e:  # noqa: BLE001
    st.markdown(f"<div class='owa-head owa-down'>Error loading {ticker}: {e}</div>",
                unsafe_allow_html=True)
    st.stop()

if not exps:
    st.markdown("<div class='owa-head owa-down'>No optionable expirations.</div>",
                unsafe_allow_html=True)
    st.stop()

default = schwab_data._next_monthly(exps)
expiry = c3.selectbox("Expiry", exps, index=exps.index(default) if default in exps else 0,
                      format_func=lambda d: d.strftime("%d-%b-%Y"))

# ---- Data + math --------------------------------------------------------
u = _underlying(ticker)
spot = u["spot"]
if spot is None:
    st.markdown("<div class='owa-head owa-down'>No underlying price.</div>",
                unsafe_allow_html=True)
    st.stop()

df = _chain(ticker, side, expiry)
if df.empty:
    st.markdown("<div class='owa-head owa-down'>No options for this expiry.</div>",
                unsafe_allow_html=True)
    st.stop()

days = max((expiry - dt.date.today()).days, 1)
D = schwab_data.dividends_before(u["div_amount"], u["div_ex_date"], expiry)
out = calc.compute(df, spot=spot, dividends=D, days=days, side=side, compound=compound)

# ---- Header line --------------------------------------------------------
nc = u.get("net_change") or 0.0
cls = "owa-up" if nc >= 0 else "owa-down"
sidelbl = "Calls" if side == "call" else "Puts"
div_txt = f"Div {u['div_amount']:.2f} ex {u['div_ex_date']:%m/%d/%y}" if u["div_ex_date"] else "Div —"
st.markdown(
    f"<div class='owa-wrap'><div class='owa-head'>"
    f"<span class='sym'>{ticker} US Equity</span> &nbsp; {spot:.2f} "
    f"<span class='{cls}'>{nc:+.2f}</span> &nbsp;|&nbsp; {sidelbl} "
    f"&nbsp;|&nbsp; Exp {expiry:%d-%b-%y} &nbsp;|&nbsp; {days} days &nbsp;|&nbsp; {div_txt}"
    f"</div>", unsafe_allow_html=True)

# ---- Table --------------------------------------------------------------
head = ("<table class='owa'><tr>"
        "<th>Strike</th><th>Bid</th><th>Ask</th><th>Price</th><th>T Val</th>"
        "<th>Stand Smpl</th><th>Stand Ann</th><th>Breakeven</th>"
        "<th>Exer Smpl</th><th>Exer Ann</th></tr>")
body = []
for _, r in out.iterrows():
    exc = " exercised" if bool(r["Exercised"]) else ""
    body.append(
        f"<tr class='{exc.strip()}'>"
        f"<td class='strike'>{r['Strike']:.2f}</td>"
        f"<td>{_fmt(r['Bid'])}</td><td>{_fmt(r['Ask'])}</td>"
        f"<td class='price'>{_fmt(r['Price'])}</td>"
        f"<td>{_fmt(r['TVal'])}</td>"
        f"<td>{_fmt(r['StandstillSimple'], pct=True)}</td>"
        f"<td>{_fmt(r['StandstillAnnual'], pct=True)}</td>"
        f"<td>{_fmt(r['Breakeven'])}</td>"
        f"<td>{_fmt(r['ExercisedSimple'], pct=True)}</td>"
        f"<td>{_fmt(r['ExercisedAnnual'], pct=True)}</td>"
        f"</tr>")
foot = ("</table><div class='owa-foot'>Price = bid (premium received on write). "
        "&nbsp; e = option expected to be exercised at expiration (estimate).</div></div>")
st.markdown(head + "".join(body) + foot, unsafe_allow_html=True)
```

- [ ] **Step 2: Smoke-run the app (manual verification)**

Run:
```bash
source .venv/bin/activate
streamlit run app.py --server.headless true
```
Expected: app starts, serves a local URL. In the browser: default `IBM`, an expiry dropdown,
a black/amber table with a yellow Price column, ITM rows showing the `e` marker. Switch the
Calls/Puts toggle and confirm the table re-renders. Stop with Ctrl-C.

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "feat(ui): streamlit terminal OWA table wiring data + calc"
```

---

### Task 10: Full regression + README run notes

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Run the whole offline test suite**

Run: `pytest -q`
Expected: PASS — all `test_calc.py` and `test_flatten.py` tests green; no network used.

- [ ] **Step 2: Update README with verified run notes**

Add a "Verified" section noting: `pytest -q` passes offline; `streamlit run app.py` renders the
terminal table for a live ticker; the dividend field-name NOTE was checked against a real quote.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: README verified run notes"
```

---

## Verification Checklist (whole feature)

- [ ] `pytest -q` passes with zero network calls (calc + flatten).
- [ ] `calc.compute` output columns exactly match the spec contract.
- [ ] Screenshot reconciliation: IBM K=195 Price 77.30, TVal ≈ 1.81 (bid-based).
- [ ] `streamlit run app.py` renders: ticker input, expiry dropdown (default 30–90 DTE monthly),
      Calls/Puts toggle, black/amber grid, yellow Price column, `e` flag on ITM rows.
- [ ] Live dividend field names verified against a real `get_quote` response.
- [ ] Live expiration-chain field names (`expirationList`/`expirationDate`) verified; dropdown non-empty.
- [ ] `from schwab import auth` succeeds in the venv (schwab-py editable install + transitive deps present).
- [ ] `.env` is gitignored; only `.env.example` is tracked.
```
