"""OWA — Covered Option Write Calculator (Streamlit UI).

UI glue only: inputs -> schwab_data (I/O) -> calc (math) -> terminal-styled HTML table.
"""
import math
import pathlib
import datetime as dt
import html as _html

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
ticker_esc = _html.escape(ticker)
side = c2.radio("Side", ["call", "put"], horizontal=True,
                format_func=lambda s: "Calls" if s == "call" else "Puts")
compound = c4.toggle("Compound", value=False)
c5.number_input("Interest %", value=7.5, step=0.25, key="interest", disabled=True)

if not ticker:
    st.stop()

try:
    exps = _expirations(ticker)
except Exception as e:  # noqa: BLE001
    st.markdown(f"<div class='owa-wrap'><div class='owa-head owa-down'>Error loading {ticker_esc}: {_html.escape(str(e))}</div></div>",
                unsafe_allow_html=True)
    st.stop()

if not exps:
    st.markdown("<div class='owa-wrap'><div class='owa-head owa-down'>No optionable expirations.</div></div>",
                unsafe_allow_html=True)
    st.stop()

default = schwab_data._next_monthly(exps)
if default is None:
    st.markdown("<div class='owa-wrap'><div class='owa-head owa-down'>No future expirations available.</div></div>",
                unsafe_allow_html=True)
    st.stop()
expiry = c3.selectbox("Expiry", exps, index=exps.index(default) if default in exps else 0,
                      format_func=lambda d: d.strftime("%d-%b-%Y"))

# ---- Data + math --------------------------------------------------------
u = _underlying(ticker)
spot = u["spot"]
if spot is None:
    st.markdown("<div class='owa-wrap'><div class='owa-head owa-down'>No underlying price.</div></div>",
                unsafe_allow_html=True)
    st.stop()

df = _chain(ticker, side, expiry)
if df.empty:
    st.markdown("<div class='owa-wrap'><div class='owa-head owa-down'>No options for this expiry.</div></div>",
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
    f"<span class='sym'>{ticker_esc} US Equity</span> &nbsp; {spot:.2f} "
    f"<span class='{cls}'>{nc:+.2f}</span> &nbsp;|&nbsp; {sidelbl} "
    f"&nbsp;|&nbsp; Exp {expiry:%d-%b-%y} &nbsp;|&nbsp; {days} days &nbsp;|&nbsp; {div_txt}"
    f"</div>", unsafe_allow_html=True)

# ---- CSV export ---------------------------------------------------------
# Export the on-screen columns. Returns are raw decimals (0.0451 = 4.51%) so the
# CSV is spreadsheet-ready for further math, not display-formatted percentages.
_export_cols = ["Strike", "Bid", "Ask", "Price", "TVal",
                "StandstillSimple", "StandstillAnnual", "Breakeven",
                "ExercisedSimple", "ExercisedAnnual", "Exercised"]
_export_round = {"Strike": 2, "Bid": 2, "Ask": 2, "Price": 2, "TVal": 2, "Breakeven": 2,
                 "StandstillSimple": 6, "StandstillAnnual": 6,
                 "ExercisedSimple": 6, "ExercisedAnnual": 6}
st.download_button(
    "⬇ Export CSV",
    data=out[_export_cols].round(_export_round).to_csv(index=False).encode("utf-8"),
    file_name=f"owa_{ticker}_{side}_{expiry:%Y-%m-%d}.csv",
    mime="text/csv",
)

# ---- Table --------------------------------------------------------------
head = ("<table class='owa'><tr>"
        "<th>Strike</th><th>Bid</th><th>Ask</th><th>Price</th><th>T Val</th>"
        "<th>Stand Smpl</th><th>Stand Ann</th><th>Breakeven</th>"
        "<th>Exer Smpl</th><th>Exer Ann</th></tr>")
body = []
for _, r in out.iterrows():
    exc = "exercised" if r["Exercised"] else ""
    body.append(
        f"<tr class='{exc}'>"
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
