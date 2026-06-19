"""OWA — Covered Option Write Calculator (Bloomberg replica).

UI glue only: inputs -> schwab_data (I/O) -> dividends/owa_dates -> calc (math)
-> terminal-styled multi-level HTML table.
"""
import math
import pathlib
import datetime as dt
import html as _html

import streamlit as st

import schwab_data
import owa_dates
import dividends
import calc

st.set_page_config(page_title="OWA — Covered Write Calculator", layout="wide")
_CSS = (pathlib.Path(__file__).parent / "style.css").read_text()
st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def _expirations(ticker):
    return schwab_data.list_expirations(ticker)


@st.cache_data(ttl=30)
def _underlying(ticker):
    return schwab_data.get_underlying(ticker)


@st.cache_data(ttl=30)
def _chain(ticker, side, expiry):
    return schwab_data.get_chain(ticker, side, expiry)


def _fmt(x, pct=False, dp=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x*100:.2f}%" if pct else f"{x:.{dp}f}"


def _err(msg):
    st.markdown(f"<div class='owa-wrap'><div class='owa-head owa-down'>{msg}</div></div>",
                unsafe_allow_html=True)
    st.stop()


# ---- Row 1 inputs: ticker / side / expiry --------------------------------
c1, c2, c3 = st.columns([2, 1, 2])
ticker = c1.text_input("Security", value="IBM").strip().upper()
ticker_esc = _html.escape(ticker)
side = c2.radio("Side", ["call", "put"], horizontal=True,
                format_func=lambda s: "Calls" if s == "call" else "Puts")
if not ticker:
    st.stop()
try:
    exps = _expirations(ticker)
except Exception as e:  # noqa: BLE001
    _err(f"Error loading {ticker_esc}: {_html.escape(str(e))}")
if not exps:
    _err("No optionable expirations.")
default = schwab_data._next_monthly(exps)
if default is None:
    _err("No future expirations available.")
expiry = c3.selectbox("Expiry", exps, index=exps.index(default) if default in exps else 0,
                      format_func=lambda d: d.strftime("%d-%b-%Y"))

# ---- Underlying + dividend prefill ---------------------------------------
u = _underlying(ticker)
spot = u["spot"]
if spot is None:
    _err("No underlying price.")

# ---- Row 2 inputs: Bloomberg calculator panel ----------------------------
p1, p2, p3, p4 = st.columns(4)
price = p1.number_input("Price", value=float(spot), step=0.01, format="%.2f")
margin = p1.number_input("Margin %", value=100.0, step=1.0, format="%.2f") / 100.0
interest = p1.number_input("Interest %", value=7.34, step=0.01, format="%.2f") / 100.0
comm_share = p2.number_input("Comm / Share", value=0.0, step=0.01, format="%.2f")
comm_ctrt = p2.number_input("Comm / Contract", value=0.0, step=0.01, format="%.2f")
trade_date = p3.date_input("Trade", value=dt.date.today())
div_ex = p3.date_input("Div Ex-Date", value=u.get("div_ex_date"))
# expiration date is the selected option expiry
compound = p4.toggle("Use Compound Interest (IRR)", value=False)
reinvest = p4.number_input("Dividend Reinvest %", value=float(u.get("div_yield") or 0.0),
                           step=0.01, format="%.2f",
                           help="Return rate earned on dividends reinvested until expiration (e.g. money-market rate). Prefilled from dividend yield.") / 100.0
div_amt = p4.number_input("Dividend Amt", value=float(u.get("per_payment") or 0.0), step=0.01, format="%.2f")

# ---- Derived dates + dividend schedule -----------------------------------
trade_settle = owa_dates.settlement_date(trade_date)
exp_settle = owa_dates.settlement_date(expiry)
days = max(owa_dates.days_between_settlements(trade_date, expiry), 1)
sched = dividends.project_schedule(div_ex, div_amt, u.get("div_freq") or 4,
                                   trade_settle, exp_settle)
div_raw = dividends.raw_total(sched)
# Display the ex-date the math actually counts (first in-window scheduled payment),
# not the raw Schwab prefill (which may be a past date). Calls only — puts ignore dividends.
show_div = side == "call" and bool(sched)
disp_ex = sched[0][0] if sched else None
commission = comm_share + comm_ctrt / 100.0

# ---- Data + math ---------------------------------------------------------
df = _chain(ticker, side, expiry)
if df.empty:
    _err("No options for this expiry.")
out = calc.compute(df, spot=price, side=side, days=days,
                   trade_settle=trade_settle, exp_settle=exp_settle,
                   div_raw=div_raw, div_schedule=sched, reinvest=reinvest,
                   margin=margin, interest=interest, commission=commission, compound=compound)

# ---- Panel summary line --------------------------------------------------
nc = u.get("net_change") or 0.0
cls = "owa-up" if nc >= 0 else "owa-down"
sidelbl = "Calls" if side == "call" else "Puts"
divline = (f"<span class='lbl'>Div Ex</span> <span class='val'>{disp_ex:%m/%d/%y}</span> "
           f"<span class='lbl'>Amt</span> <span class='val'>{div_amt:.2f}</span> "
           f"<span class='lbl'>Tot@Exp</span> <span class='val'>{div_raw:.2f}</span>"
           ) if show_div else "<span class='lbl'>Div</span> —"
st.markdown(
    f"<div class='owa-wrap'><div class='owa-head'>"
    f"<span class='sym'>{ticker_esc} US Equity</span> &nbsp; {price:.2f} "
    f"<span class='{cls}'>{nc:+.2f}</span> &nbsp;|&nbsp; {sidelbl} &nbsp;|&nbsp; "
    f"Trade {trade_settle:%d-%b-%y} &nbsp;|&nbsp; Exp {exp_settle:%d-%b-%y} &nbsp;|&nbsp; "
    f"{days} days &nbsp;|&nbsp; {'Compound (IRR)' if compound else 'Simple'} &nbsp;|&nbsp; {divline}"
    f"</div></div>", unsafe_allow_html=True)

# ---- Multi-level table ---------------------------------------------------
ann = "IRR" if compound else "Annual"
head = (
    "<div class='owa-wrap'><table class='owa'>"
    "<tr class='grp'>"
    "<th class='spacer'></th><th class='spacer'></th><th class='spacer'></th>"
    "<th class='spacer'></th><th class='spacer'></th>"
    "<th colspan='2'>Standstill</th><th colspan='2'>Breakeven</th>"
    "<th colspan='2'>Exercised</th><th colspan='2' class='div'>Dividend</th></tr>"
    "<tr class='sub'>"
    "<th>Strike</th><th>Bid</th><th>Ask</th><th>Price</th><th>T Val</th>"
    f"<th>CoC</th><th>{ann}</th><th>Target</th><th>{ann}</th><th>CoC</th><th>{ann}</th>"
    "<th class='div'>Ex-Date</th><th class='div'>Amt</th></tr>")

div_cell_date = f"{disp_ex:%m/%d/%y}" if show_div else "—"
div_cell_amt = f"{div_amt:.2f}" if show_div else "—"
body = []
for idx, (_, r) in enumerate(out.iterrows()):
    exc = "exercised" if r["Exercised"] else ""
    # show the dividend only on the first row (like the screen)
    dd = div_cell_date if idx == 0 else ""
    da = div_cell_amt if idx == 0 else ""
    body.append(
        f"<tr class='{exc}'>"
        f"<td class='strike'>{r['Strike']:.2f}</td>"
        f"<td>{_fmt(r['Bid'])}</td><td>{_fmt(r['Ask'])}</td>"
        f"<td class='price'>{_fmt(r['Price'])}</td><td>{_fmt(r['TVal'])}</td>"
        f"<td>{_fmt(r['StandstillCoC'], pct=True)}</td><td>{_fmt(r['StandstillAnnual'], pct=True)}</td>"
        f"<td>{_fmt(r['Breakeven'])}</td><td>{_fmt(r['BreakevenAnnual'], pct=True)}</td>"
        f"<td>{_fmt(r['ExercisedCoC'], pct=True)}</td><td>{_fmt(r['ExercisedAnnual'], pct=True)}</td>"
        f"<td class='div'>{dd}</td><td class='div'>{da}</td>"
        f"</tr>")
foot = ("</table><div class='owa-foot'>Price = bid (premium received on write). "
        "CoC = cash-on-cash (simple). IRR = dated-cashflow XIRR (Compound mode). "
        "&nbsp; e = expected exercise at expiration.</div></div>")
st.markdown(head + "".join(body) + foot, unsafe_allow_html=True)

# ---- CSV export ----------------------------------------------------------
_export_cols = ["Strike", "Bid", "Ask", "Price", "TVal", "Equity",
                "StandstillCoC", "StandstillAnnual", "Breakeven", "BreakevenAnnual",
                "ExercisedCoC", "ExercisedAnnual", "Exercised"]
_round = {k: (6 if "CoC" in k or "Annual" in k else 2) for k in _export_cols if k != "Exercised"}
st.download_button(
    "⬇ Export CSV",
    data=out[[c for c in _export_cols if c in out.columns]].round(_round).to_csv(index=False).encode("utf-8"),
    file_name=f"owa_{ticker}_{side}_{expiry:%Y-%m-%d}.csv",
    mime="text/csv",
)
