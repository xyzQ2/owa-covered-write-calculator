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
    row = df.iloc[0]
    assert row["Bid"] == 5.10
    assert row["Ask"] == 5.50


def test_flatten_sorted_by_strike():
    df = schwab_data.flatten_chain(_load(), side="call")
    assert list(df["Strike"]) == sorted(df["Strike"])


def test_flatten_missing_call_exp_date_map_yields_empty():
    # A chain with no callExpDateMap at all must return an empty DataFrame without error.
    chain = {"putExpDateMap": {}}
    df = schwab_data.flatten_chain(chain, side="call")
    assert df.empty


def test_flatten_option_with_null_strike_is_skipped():
    # An option record missing strikePrice must be silently skipped (Fix 1).
    chain = {
        "callExpDateMap": {
            "2026-09-18:96": {
                "195.0": [
                    {"strikePrice": None, "bid": 1.0, "ask": 1.5, "mark": 1.25,
                     "last": 1.1, "daysToExpiration": 96,
                     "symbol": "SKIP", "description": "null-strike option"},
                    {"strikePrice": 195.0, "bid": 77.30, "ask": 80.45, "mark": 78.0,
                     "last": 79.0, "daysToExpiration": 96,
                     "symbol": "KEEP", "description": "valid option"},
                ]
            }
        }
    }
    df = schwab_data.flatten_chain(chain, side="call")
    assert len(df) == 1
    assert df.iloc[0]["Strike"] == 195.0
    assert df.iloc[0]["Symbol"] == "KEEP"


def test_flatten_null_bid_ask_passes_through_as_none():
    # Bid/Ask of None in the raw option must survive into the DataFrame as None (not coerced).
    chain = {
        "callExpDateMap": {
            "2026-09-18:96": {
                "200.0": [
                    {"strikePrice": 200.0, "bid": None, "ask": None, "mark": 1.5,
                     "last": 1.4, "daysToExpiration": 30,
                     "symbol": "IBM260918C00200000", "description": "IBM Sep 18 2026 200 Call"},
                ]
            }
        }
    }
    df = schwab_data.flatten_chain(chain, side="call")
    assert len(df) == 1
    row = df.iloc[0]
    assert row["Bid"] is None
    assert row["Ask"] is None
    assert row["Mark"] == 1.5
