"""Zippto Night Owl dashboard (Streamlit). Run: streamlit run app/streamlit_app.py"""
import json, pathlib
import numpy as np, pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st

ROOT = pathlib.Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Zippto Night Owl", layout="wide")
BLUE, ORANGE = "#257de0", "#f47230"
STORE_NIGHT_COST = 2300.0
LAUNCH = pd.Timestamp("2026-09-28")

@st.cache_data
def load():
    d = pd.read_parquet(ROOT / "data/clean/dashboard_orders.parquet")
    st_ = pd.read_csv(ROOT / "data/raw/stores.csv")
    ea = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv").merge(pd.read_csv(ROOT / "data/raw/customers.csv")[["customer_id", "city"]], on="customer_id")
    return d, st_, ea
d, stores, users = load()
exp = json.load(open(ROOT / "outputs/experiment.json")); cl = json.load(open(ROOT / "outputs/cleaning_log.json"))

st.title("Zippto Night Owl: are late-night orders making money?")
with st.sidebar:
    st.header("Filters")
    cities = st.multiselect("City", sorted(d.city.unique()), default=sorted(d.city.unique()))
    bands = st.multiselect("Hour band (IST)", sorted(d.hour_band.unique()), default=sorted(d.hour_band.unique()))
    wk = st.slider("Week (1 = 3 Aug; launch = week 9)", 1, 16, (1, 16))
    grp = st.radio("Experiment group", ["All", "free_delivery", "control"], horizontal=True)
    st.caption("Groups were assigned on 28 Sep to every user, so group filtering is meaningful from launch (week 9).")

f = d[d.city.isin(cities) & d.hour_band.isin(bands) & d.week_no.between(*wk)]
if grp != "All":
    f = f[f.experiment_group == grp]

def store_cost(frame_cities, bands_sel, wk_sel, group):
    """Fixed night store cost for the selection: night-enabled stores in the selected cities x nights in range since launch x Rs2300.
    Charged only if the night band is selected; for a group filter, scaled by that group's share of assigned users."""
    if "00-04 Night" not in bands_sel: return 0.0
    first_day = max(pd.Timestamp("2026-08-03") + pd.Timedelta(days=7 * (wk_sel[0] - 1)), LAUNCH)
    last_day = min(pd.Timestamp("2026-08-03") + pd.Timedelta(days=7 * wk_sel[1] - 1), pd.Timestamp("2026-11-22"))
    nights = max((last_day - first_day).days + 1, 0)
    ns = stores[stores.night_enabled & stores.city.isin(frame_cities)].shape[0]
    cost = ns * nights * STORE_NIGHT_COST
    if group != "All":
        u = users[users.city.isin(frame_cities)]
        cost *= (u.experiment_group == group).mean()
    return cost

def kpis(x, cost):
    if len(x) == 0: return {}
    cm = (x.net_revenue - x.rider_cost - x.packaging_cost).sum() - cost
    night = x[x.is_night]; cust = night.groupby("customer_id").size()
    return dict(orders=len(x), gmv=x.gmv.sum(), net_gmv=(x.gmv - x.refund_amt).sum(), aov=x.gmv.mean(), cm_order=cm / len(x), cm_total=cm,
                on_time=100 * x.on_time.mean(), refund=100 * x.refund_amt.sum() / x.gmv.sum(),
                night_repeat=(100 * (cust >= 2).mean() if len(cust) else np.nan))

cost = store_cost(cities, bands, wk, grp)
k = kpis(f, cost)
tab1, tab2, tab3, tab4 = st.tabs(["Overview", "Unit economics & drill-down", "Experiment", "Data quality"])

with tab1:
    if not k: st.warning("No orders for this selection."); st.stop()
    c = st.columns(6)
    c[0].metric("Orders", f"{k['orders']:,}"); c[1].metric("GMV", f"₹{k['gmv']/1e6:,.1f}M"); c[2].metric("AOV", f"₹{k['aov']:,.0f}")
    c[3].metric("Margin / order", f"₹{k['cm_order']:,.1f}"); c[4].metric("On-time %", f"{k['on_time']:.1f}%")
    c[5].metric("Night repeat rate", "n/a" if np.isnan(k["night_repeat"]) else f"{k['night_repeat']:.1f}%",
                help="Customers with ≥1 night order in this selection who placed ≥2.")
    st.caption(f"Night store cost in selection: ₹{cost:,.0f} (16 night-enabled stores × nights since launch × ₹2,300, filtered to selected cities/weeks). Net GMV ₹{k['net_gmv']/1e6:,.2f}M, refund rate {k['refund']:.2f}%.")
    f2 = f.assign(side=np.where(f.is_night, "Night (00-04)", "Day"))
    wkly = f2.groupby(["week_no", "side"]).agg(orders=("order_id", "size"), gmv=("gmv", "sum")).reset_index()
    a, b = st.columns(2)
    a.plotly_chart(px.line(wkly, x="week_no", y="orders", color="side", markers=True, color_discrete_map={"Night (00-04)": ORANGE, "Day": BLUE},
                           title="Orders per week", labels={"week_no": "Week (9 = launch)", "orders": "Orders"}).update_layout(legend_title=None), width="stretch")
    hrs = f.groupby("hour").agg(orders=("order_id", "size")).reset_index()
    a2 = px.bar(hrs, x="hour", y="orders", title="Orders by hour of day (IST)", labels={"hour": "Hour of day (IST)", "orders": "Orders"}); a2.update_traces(marker_color=BLUE); b.plotly_chart(a2, width="stretch")
    st.subheader("Drill-down")
    lvl = st.radio("Drill to", ["City", "Store", "Week"], horizontal=True)
    keycol = {"City": "city", "Store": "store_id", "Week": "week_no"}[lvl]
    g = f.groupby(keycol).apply(lambda x: pd.Series(dict(orders=len(x), gmv=x.gmv.sum(), aov=x.gmv.mean(), on_time_pct=100 * x.on_time.mean(),
                                                         var_margin_per_order=(x.net_revenue - x.rider_cost - x.packaging_cost).mean(),
                                                         refund_rate_pct=100 * x.refund_amt.sum() / x.gmv.sum())), include_groups=False).round(2)
    g.columns = ["Orders", "GMV (₹)", "AOV (₹)", "On-time %", "Variable margin / order (₹, before store cost)", "Refund rate %"]
    st.dataframe(g.style.format({"Orders": "{:,.0f}", "GMV (₹)": "{:,.0f}", "AOV (₹)": "{:,.0f}", "On-time %": "{:.1f}", "Variable margin / order (₹, before store cost)": "{:.1f}", "Refund rate %": "{:.2f}"}), width="stretch")

with tab2:
    st.markdown("**Contribution margin per order** = 22% × (GMV − discount) + delivery fee − rider (by hour) − ₹7 packaging − night store cost "
                "(₹2,300 × every night-enabled store-night since launch, including empty ones). Post-launch orders only.")
    pu = pd.read_csv(ROOT / "outputs/unit_econ_band_city.csv")
    pu = pu[pu.city.isin(cities)]
    fig = px.bar(pu, x="hour_band", y="cm_total", color="city", title="Contribution margin ₹ total since launch, by hour band and city", barmode="group")
    st.plotly_chart(fig, width="stretch")
    ue = json.load(open(ROOT / "outputs/unit_econ.json"))
    wf = ue["waterfall"]
    labs = ["GMV", "Discount", "Goods margin 22%", "Delivery fee"]
    for side, col in [("night", ORANGE), ("day", BLUE)]:
        w = wf[side]
        steps = [("Goods margin (22% × net GMV)", w["goods_margin"]), ("Delivery fee", w["delivery_fee"]), ("Rider", w["rider"]), ("Packaging", w["packaging"]), ("Night store cost", w["store"])]
        fg = go.Figure(go.Waterfall(x=[s[0] for s in steps] + ["Contribution margin"], y=[s[1] for s in steps] + [0],
                                    measure=["relative"] * 5 + ["total"], connector={"line": {"color": "#999"}},
                                    increasing={"marker": {"color": BLUE}}, decreasing={"marker": {"color": ORANGE}}, totals={"marker": {"color": "#555"}}))
        fg.update_layout(title=f"{side.title()} order: ₹ per order (since launch) → ₹{w['cm']:.1f}", showlegend=False)
        st.plotly_chart(fg, width="stretch")
    be = ue["breakeven"]
    st.info(f"Break-even needs ≈ {be['breakeven_orders_per_store_night']:.0f} night orders per store-night (₹2,300 ÷ ₹{be['var_cm_per_night_order']:.1f} variable margin). Actual: {be['actual_orders_per_store_night']:.1f}.")
    bc = pd.DataFrame(ue["by_city_night"]).T[["orders", "stores", "orders_per_store_night", "var_cm", "cm_per_order", "cm_total"]].round(1)
    st.dataframe(bc, width="stretch")

with tab3:
    w = pd.DataFrame(exp["weekly"])
    o_ = exp["outcomes_all_weeks"]
    c = st.columns(4)
    c[0].metric("Night orders / assigned user", f"{o_['frequency_per_assigned_user']['treat']:.3f} vs {o_['frequency_per_assigned_user']['control']:.3f}",
                f"{100*o_['frequency_per_assigned_user']['lift']:+.1f}% (95% CI {100*o_['frequency_per_assigned_user']['rel_lo']:+.0f} to {100*o_['frequency_per_assigned_user']['rel_hi']:+.0f}%)")
    c[1].metric("Conversion (≥1 night order)", f"{100*o_['conversion']['free']:.1f}% vs {100*o_['conversion']['control']:.1f}%", f"p = {o_['conversion']['p']:.2f} (n.s.)")
    c[2].metric("Night margin / assigned user (before fixed cost)", f"₹{o_['night_var_cm_per_assigned_user']['treat']:.1f} vs ₹{o_['night_var_cm_per_assigned_user']['control']:.1f}",
                f"{o_['night_var_cm_per_assigned_user']['diff']:+.1f}")
    c[3].metric("Week-8 lift", f"{100*w.lift.iloc[-1]:+.1f}%", f"CI {100*w.rel_lo.iloc[-1]:+.0f} to {100*w.rel_hi.iloc[-1]:+.0f}%")
    fig = go.Figure()
    fig.add_bar(x=w.week, y=100 * w.lift, marker_color=ORANGE, error_y=dict(type="data", symmetric=False, array=100 * (w.rel_hi - w.lift), arrayminus=100 * (w.lift - w.rel_lo)), name="lift %")
    fig.update_layout(title="Weekly lift of free delivery vs control (%, 95% CI): a fading novelty effect", xaxis_title="Week since launch")
    st.plotly_chart(fig, width="stretch")
    fig2 = px.line(w.melt(id_vars="week", value_vars=["free", "control"], var_name="group", value_name="night orders per user"), x="week", y="night orders per user", color="group",
                   markers=True, color_discrete_map={"free": ORANGE, "control": BLUE}); st.plotly_chart(fig2, width="stretch")
    st.json(exp["randomisation"]["balance"], expanded=False)

with tab4:
    st.dataframe(pd.DataFrame(cl["steps"])[["step", "issue", "rows_affected", "rows_before", "rows_after", "fix"]], width="stretch")
    st.json(cl["reconciliation"])
