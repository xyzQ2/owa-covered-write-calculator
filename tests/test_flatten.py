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
