"""Zippto Night Owl dashboard (Streamlit).

Run locally:   streamlit run dashboard/app.py
Data:          dashboard/data/orders_clean.parquet (written by notebooks/analysis.ipynb)
"""
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")

DATA = Path(__file__).parent / "data"
CITY_COLORS = {"Bengaluru": "#257de0", "Mumbai": "#f47230", "Gurugram": "#00b894", "Hyderabad": "#f2a600"}
GROUP_COLORS = {"control": "#257de0", "free_delivery": "#f47230"}
LAUNCH = pd.Timestamp("2026-09-28")


@st.cache_data
def load():
    o = pd.read_parquet(DATA / "orders_clean.parquet")
    c = pd.read_parquet(DATA / "cancelled.parquet")
    for df in (o, c):
        df["week_start"] = pd.to_datetime(df["week_start"])
    o["order_date"] = pd.to_datetime(o["order_date"])
    o["on_time"] = o.delivered_minutes <= o.promised_minutes
    return o, c


AXIS_NAMES = {"week_start": "Week starting", "orders": "Orders", "margin": "₹ per order", "hour_band": "Hour band",
              "per_1000_customers": "Night orders per 1,000 customers", "experiment_group": "Experiment group",
              "value": "Day orders per customer"}


def show(container, fig):
    """Draw a chart with readable axis names. Drag-to-zoom is off so scrolling on a phone doesn't zoom the chart."""
    for axis in [*fig.select_xaxes(), *fig.select_yaxes()]:
        if axis.title.text in AXIS_NAMES:
            axis.title.text = AXIS_NAMES[axis.title.text]
    fig.update_layout(dragmode=False)
    container.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


orders, cancelled = load()
weeks = sorted(orders.week_start.unique())

# ------------------------------------------------------------------ filters
st.title("🦉 Zippto Night Owl")
st.caption("Cleaned data · delivered orders · 3 Aug – 22 Nov 2026 · all times IST · night = 00:00–03:59 · "
           "margin = contribution margin per order after rider, packaging and night store costs")

with st.expander("Key findings (8 weeks since the 28 Sep night launch)", expanded=False):
    st.markdown(
        "- **Nights lose ₹24 an order** (−₹7.15 L in 8 weeks). The ₹2,300 each night store costs per night is the "
        "problem: a store needs about 39 orders a night to cover it. Bengaluru does 45, Mumbai 40, Gurugram and Hyderabad 23.\n"
        "- **Free delivery** raised night orders 15% on average, but the lift fell from 37% in week 1 to zero by week 8. "
        "It didn't bring in new night customers or more day orders, and cost ₹7.75 of margin per customer.\n"
        "- **What I'd do:** end free delivery, keep nights in Bengaluru and Mumbai, pause or shrink Gurugram and Hyderabad.")

f1, f2, f3 = st.columns(3)
cities = f1.multiselect("City", list(CITY_COLORS), default=list(CITY_COLORS))
bands = f2.multiselect("Hour band", sorted(orders.hour_band.unique()), default=sorted(orders.hour_band.unique()))
groups = f3.multiselect("Experiment group", ["control", "free_delivery"], default=["control", "free_delivery"])

# Tap-only week filter: nothing to drag or type, so it can't change while scrolling on a phone.
WEEK_SETS = {"All 16 weeks": weeks, "Before night launch": [w for w in weeks if w < LAUNCH],
             "Since night launch": [w for w in weeks if w >= LAUNCH], "Last 4 weeks": weeks[-4:]}
period = st.radio("Weeks", [*WEEK_SETS, "Pick weeks"], horizontal=True)
if period == "Pick weeks":
    picked = st.pills("Tap the weeks you want (each starts on a Monday). With none tapped, all 16 are shown.", weeks,
                      selection_mode="multi", format_func=lambda d: pd.Timestamp(d).strftime("%d %b"))
    week_list = picked or weeks
else:
    week_list = WEEK_SETS[period]


def apply(df):
    return df[df.city.isin(cities) & df.hour_band.isin(bands) & df.experiment_group.isin(groups)
              & df.week_start.isin(week_list)]


d = apply(orders)
cx = apply(cancelled)
if d.empty:
    st.warning("No orders match these filters.")
    st.stop()

# ------------------------------------------------------------------ KPI row
n = len(d)
cust = d.groupby("customer_id").size()
k = st.columns(6)
k[0].metric("Orders", f"{n:,}")
k[1].metric("GMV", f"₹{d.gmv.sum() / 1e5:,.1f} L")
k[2].metric("AOV", f"₹{d.gmv.mean():,.0f}")
_cm = d.contribution_margin.mean()
k[3].metric("Margin / order", f"{'−' if _cm < 0 else ''}₹{abs(_cm):,.1f}",
            help="22% × (GMV − discount − refund) + delivery fee − rider − ₹7 packaging − night store cost share")
k[4].metric("Repeat rate", f"{(cust >= 2).mean():.1%}", help="Share of customers in the selection with 2+ orders in it")
k[5].metric("On-time %", f"{d.on_time.mean():.1%}", help="Delivered within promised minutes")
st.caption(f"{d.customer_id.nunique():,} customers · total margin ₹{d.contribution_margin.sum() / 1e5:,.2f} L · "
           f"cancel rate {len(cx) / (len(cx) + n):.1%} · refund rate {d.is_refunded.mean():.1%}")

tab_trend, tab_band, tab_exp, tab_drill, tab_bonus, tab_dq, tab_ask = st.tabs(
    ["📈 Trends", "🕛 Hour bands & cities", "🧪 Experiment", "🔎 Drill-down", "🔮 Forecast & habit",
     "🧹 Data quality", "💬 Ask the data"])

# ------------------------------------------------------------------ trends
with tab_trend:
    w = d.groupby(["week_start", "city"]).agg(orders=("order_id", "size"), margin=("contribution_margin", "mean"),
                                              gmv=("gmv", "sum")).reset_index()
    c1, c2 = st.columns(2)
    fig = px.line(w, x="week_start", y="orders", color="city", color_discrete_map=CITY_COLORS, markers=True,
                  title="Orders per week")
    fig.add_vline(x=LAUNCH, line_dash="dot", line_color="gray")
    fig.add_annotation(x=LAUNCH, y=1, yref="paper", text="night launch", showarrow=False, xanchor="left")
    show(c1, fig)
    fig = px.line(w, x="week_start", y="margin", color="city", color_discrete_map=CITY_COLORS, markers=True,
                  title="Margin per order (₹)")
    fig.add_hline(y=0, line_color="black", line_width=1)
    show(c2, fig)

# ------------------------------------------------------------------ hour band x city
with tab_band:
    b = d.groupby("hour_band").agg(orders=("order_id", "size"), net_revenue=("net_revenue", "mean"),
                                   rider=("rider_cost", "mean"), packaging=("packaging_cost", "mean"),
                                   night_store=("store_cost", "mean"), margin=("contribution_margin", "mean")).reset_index()
    c1, c2 = st.columns([3, 2])
    fig = px.bar(b, x="hour_band", y="margin", text_auto=".0f", title="Margin per order by hour band (₹)",
                 color=b.margin.lt(0).map({True: "Loss", False: "Profit"}),
                 color_discrete_map={"Loss": "#ec4647", "Profit": "#257de0"})
    fig.update_layout(showlegend=False)
    show(c1, fig)
    hm = d.pivot_table(index="hour_band", columns="city", values="contribution_margin", aggfunc="mean").round(1)
    c2.markdown("**Margin per order: hour band × city (₹)**")
    c2.dataframe(hm.style.background_gradient(cmap="RdBu", vmin=-60, vmax=60).format("{:.1f}"), width="stretch")
    st.markdown("**Unit economics waterfall by hour band (₹ per order)**")
    st.dataframe(b.round(1), width="stretch", hide_index=True)

# ------------------------------------------------------------------ experiment
with tab_exp:
    st.markdown("Free delivery waives the ₹25 **night** fee for a random half of customers from launch night. "
                "The full statistics are in the notebook.")
    night = d[d.order_hour < 4]
    if night.empty:
        st.info("Include the night hour band to see the experiment.")
    else:
        users = pd.read_parquet(DATA / "users.parquet")          # all 42,000 assigned customers
        users = users[users.city.isin(cities)]
        size = users.groupby("experiment_group").size()
        e = night.groupby(["week_start", "experiment_group"]).size().rename("orders").reset_index()
        e["per_1000_customers"] = e.orders / e.experiment_group.map(size) * 1000
        c1, c2 = st.columns(2)
        fig = px.line(e, x="week_start", y="per_1000_customers", color="experiment_group", markers=True,
                      color_discrete_map=GROUP_COLORS, title="Night orders per 1,000 customers per week")
        show(c1, fig)
        g = night.groupby("experiment_group").agg(orders=("order_id", "size"), aov=("gmv", "mean"),
                                                  fee=("delivery_fee", "mean"), margin=("contribution_margin", "mean"),
                                                  total_margin=("contribution_margin", "sum")).reset_index()
        fig = px.bar(g, x="experiment_group", y="margin", color="experiment_group", color_discrete_map=GROUP_COLORS,
                     text_auto=".1f", title="Night margin per order (₹)")
        fig.update_layout(showlegend=False)
        show(c2, fig)
        st.dataframe(g.round(1), width="stretch", hide_index=True)
    st.markdown("**Full readout (all cities, all customers, 8 weeks; from the notebook, not filtered)**")
    st.dataframe(pd.read_csv(DATA / "m4_experiment_results.csv").round(4), width="stretch", hide_index=True)
    nov = pd.read_csv(DATA / "m4_novelty_weekly.csv")
    fig = go.Figure(go.Scatter(x=nov.week, y=nov.lift * 100, mode="markers+lines", marker_color="#f47230",
                               error_y=dict(type="data", symmetric=False, array=(nov.ci_high - nov.lift) * 100,
                                            arrayminus=(nov.lift - nov.ci_low) * 100)))
    fig.add_hline(y=0, line_color="black", line_width=1)
    fig.update_layout(title="Novelty check: lift in night orders per customer by week since launch (95% CI)",
                      xaxis_title="Week since launch", yaxis_title="% lift")
    show(st, fig)

# ------------------------------------------------------------------ drill-down
with tab_drill:
    st.markdown("Pick a city, then a store, then a week to drill down.")
    lvl1 = d.groupby("city").agg(orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                 margin_per_order=("contribution_margin", "mean"), on_time=("on_time", "mean")).round(2)
    st.dataframe(lvl1, width="stretch")
    city = st.selectbox("City", lvl1.index)
    dc = d[d.city == city]
    lvl2 = dc.groupby("store_id").agg(orders=("order_id", "size"), night_orders=("order_hour", lambda h: (h < 4).sum()),
                                      aov=("gmv", "mean"), margin_per_order=("contribution_margin", "mean"),
                                      on_time=("on_time", "mean")).round(2)
    st.dataframe(lvl2, width="stretch")
    store = st.selectbox("Store", lvl2.index)
    ds = dc[dc.store_id == store]
    lvl3 = ds.groupby(["week_start", "hour_band"]).agg(orders=("order_id", "size"),
                                                       margin_per_order=("contribution_margin", "mean")).round(1).reset_index()
    fig = px.bar(lvl3, x="week_start", y="orders", color="hour_band", title=f"{store}: orders per week by hour band")
    show(st, fig)
    week = st.selectbox("Week", sorted(ds.week_start.dt.date.unique()))
    st.dataframe(ds[ds.week_start.dt.date == week].sort_values("created_ist")
                 [["order_id", "created_ist", "hour_band", "experiment_group", "gmv", "discount", "refund_amount",
                   "delivery_fee", "contribution_margin", "delivered_minutes", "promised_minutes"]],
                 width="stretch", hide_index=True)

# ------------------------------------------------------------------ bonus: forecast and habit
with tab_bonus:
    st.markdown("Bonus analyses from the notebook (not affected by the filters above).")
    nd = pd.read_csv(DATA / "night_daily.csv", parse_dates=["order_date"])
    fc = pd.read_csv(DATA / "forecast_daily.csv", parse_dates=["date"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=nd.order_date, y=nd.night_orders, name="Actual night orders", line_color="#257de0"))
    fig.add_trace(go.Scatter(x=pd.concat([fc.date, fc.date[::-1]]), y=pd.concat([fc.hi80, fc.lo80[::-1]]),
                             fill="toself", fillcolor="rgba(244,114,48,0.15)", line_color="rgba(0,0,0,0)", name="80% interval"))
    fig.add_trace(go.Scatter(x=fc.date, y=fc.keep_waiver, name="Forecast: keep free delivery", line_color="#f47230"))
    fig.add_trace(go.Scatter(x=fc.date, y=fc.end_waiver, name="Forecast: end free delivery", line=dict(color="black", dash="dash")))
    fig.update_layout(title="4-week night demand forecast (delivered night orders per day)")
    show(st, fig)
    c1, c2 = st.columns(2)
    c1.markdown("**Weekly forecast**")
    c1.dataframe(pd.read_csv(DATA / "bonus_forecast_weekly.csv"), width="stretch", hide_index=True)
    bt = pd.read_csv(DATA / "bonus_forecast_backtest.csv").iloc[0]
    c2.markdown("**Backtest** (fit on weeks 3–6, predict weeks 7–8)")
    c2.metric("Daily error (MAPE)", f"{bt.daily_mape:.1%}", help=f"Naive last-week average: {bt.naive_daily_mape:.1%}")
    c2.metric("2-week total error", f"{bt.two_week_total_error:+.1%}")
    c2.metric("Days inside 80% interval", f"{bt.share_days_in_80pct_interval:.0%}")
    hw = pd.read_csv(DATA / "bonus_halo_weekly.csv", parse_dates=["week_start"])
    fig = px.line(hw, x="week_start", y=["night_buyers", "other_customers_matched"], markers=True,
                  color_discrete_sequence=["#257de0", "#999999"],
                  title="Do night users order more during the day too? Day orders per customer per week")
    fig.add_vline(x=LAUNCH, line_dash="dot", line_color="gray")
    show(st, fig)
    st.caption("Other customers are weighted to match night buyers' order counts before launch. The lines stay together "
               "after launch, so night buyers don't order more by day.")

# ------------------------------------------------------------------ data quality
with tab_dq:
    st.markdown("Every cleaning step and its row counts, computed in `sql/01_clean.sql` (not typed by hand).")
    st.dataframe(pd.read_csv(DATA / "m1_data_quality_log.csv"), width="stretch", hide_index=True)

# ------------------------------------------------------------------ ask the data
with tab_ask:
    st.markdown("Ask a question in plain English. Claude writes one DuckDB `SELECT` over the cleaned `orders` "
                "table (the current filters do **not** apply), the app runs it read-only and shows the SQL so you can check it.")
    try:
        key = st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        key = None
    examples = {
        "Night margin per order by city": "SELECT city, round(avg(contribution_margin), 2) AS cm_per_night_order, count(*) AS orders "
                                          "FROM orders WHERE is_night GROUP BY city ORDER BY cm_per_night_order",
        "Which store had the most night orders?": "SELECT store_id, city, count(*) AS night_orders FROM orders WHERE is_night "
                                                 "GROUP BY ALL ORDER BY night_orders DESC LIMIT 5",
        "On-time % by hour band": "SELECT hour_band, round(100 * avg((delivered_minutes <= promised_minutes)::INT), 1) AS on_time_pct "
                                  "FROM orders GROUP BY 1 ORDER BY 1",
        "Weekly night orders, free delivery vs control": "SELECT week_start, experiment_group, count(*) AS night_orders FROM orders "
                                                         "WHERE is_night GROUP BY ALL ORDER BY 1, 2",
    }
    ex = st.selectbox("Try an example (SQL written in advance, runs on the live data)", ["—"] + list(examples))
    if ex != "—":
        st.code(examples[ex], language="sql")
        exc = duckdb.connect(config={"enable_external_access": False})
        exc.register("orders", orders)
        st.dataframe(exc.sql(examples[ex]).df(), width="stretch", hide_index=True)
    if not key:
        st.info("Live questions are off: add `ANTHROPIC_API_KEY` in the app's Streamlit secrets to turn them on.")
    else:
        import anthropic

        schema = ", ".join(f"{c} {str(t)}" for c, t in orders.dtypes.items())
        system = (
            "You translate questions about Zippto's grocery orders into ONE DuckDB SQL SELECT statement over the table "
            f"`orders` with columns: {schema}. Rows are DELIVERED orders only, already cleaned. Times are IST; "
            "is_night = order_hour < 4; hour_band like '1 Night 00-04'; experiment_group is control or free_delivery; "
            "contribution_margin is rupees per order; week_start is the Monday of the week. "
            "Reply with only the SQL, no prose, no code fences. Never modify data.")
        q = st.text_input("Question", placeholder="Which city had the highest night margin per order in November?")
        if q:
            client = anthropic.Anthropic(api_key=key)
            with st.spinner("Writing SQL…"):
                resp = client.beta.messages.create(model="claude-opus-5-5", max_tokens=2000, system=system,
                                                   output_config={"effort": "low"},
                                                   betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                                   messages=[{"role": "user", "content": q}])
            if resp.stop_reason == "refusal":
                st.error("The model declined this question.")
            else:
                sql = "".join(b.text for b in resp.content if b.type == "text").strip().strip("`").removeprefix("sql").strip()
                st.code(sql, language="sql")
                if not sql.lower().lstrip("(").startswith(("select", "with")) or ";" in sql.rstrip(";"):
                    st.error("Only a single SELECT is allowed.")
                else:
                    con = duckdb.connect(config={"enable_external_access": False})  # no file or network reads
                    con.register("orders", orders)
                    try:
                        st.dataframe(con.sql(f"SELECT * FROM ({sql.rstrip(';')}) LIMIT 500").df(), width="stretch")
                    except Exception as ex:
                        st.error(f"Query failed: {ex}")

st.caption("[Code, SQL and notebook](https://github.com/gunasekaran191105/zippto-night-owl) · "
           "[Report and CFO memo](https://github.com/gunasekaran191105/zippto-night-owl/blob/main/report/Zippto_Night_Owl_Report.pdf)")
