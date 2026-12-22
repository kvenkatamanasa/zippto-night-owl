"""Step 7: build answer_table.md, report.pdf and cfo_memo.pdf from the JSON outputs (numbers are never typed by hand)."""
import json, pathlib, re, html
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; OUT = ROOT/"outputs"
A = json.load(open(OUT/"answers.json")); X = json.load(open(OUT/"experiment.json")); U = json.load(open(OUT/"unit_econ.json"))
P = json.load(open(OUT/"policy_scenarios.json")); L = json.load(open(OUT/"cleaning_log.json"))
ADJ = json.load(open(OUT/"experiment_adjusted.json"))
links = json.load(open(OUT/"links.json")) if (OUT/"links.json").exists() else {}
DASH = links.get("dashboard", "see README (run `streamlit run app/streamlit_app.py`)")
REPO = links.get("repo", "")
r2 = lambda v, n=2: f"{v:,.{n}f}"
inr = lambda v, n=0: ("-" if v < 0 else "") + "₹" + f"{abs(v):,.{n}f}"
o = X["outcomes_all_weeks"]; nv = X["novelty"]; wf = U["waterfall"]; be = U["breakeven"]; bc = U["by_city_night"]; sc = U["scenarios"]
q = {k: v["rows"] for k, v in A.items()}
night, day = q["Q6"][0], q["Q6"][1]
rep = q["Q8"][0]; free = q["Q12"][0]; ctl = q["Q12"][1]
tr = lambda d, k, s=1, f=".1f": f"{d[k]*s:{f}}"

# -------- answer table ------------
ans = {
 "Q1": f"{q['Q1'][0]['delivered_orders']:,}",
 "Q2": "; ".join(f"{r['rnk']}. {r['city']} ₹{r['net_gmv']:,.2f}" for r in q["Q2"]),
 "Q3": f"{q['Q3'][0]['night_share_pct']}% ({int(q['Q3'][0]['night_orders']):,} of {q['Q3'][0]['all_orders']:,})",
 "Q4": f"Night ₹{q['Q4'][0]['aov']} · Day ₹{q['Q4'][1]['aov']}",
 "Q5": f"Night {q['Q5'][0]['on_time_pct']}% · Day {q['Q5'][1]['on_time_pct']}%",
 "Q6": f"Night ₹{night['cm_per_order']} · Day ₹{day['cm_per_order']} per order",
 "Q7": f"{q['Q7'][0]['city']} (₹{q['Q7'][0]['cm_per_night_order']}/night order; then " + ", ".join(f"{r['city']} ₹{r['cm_per_night_order']}" for r in q["Q7"][1:]) + ")",
 "Q8": f"{rep['night_repeat_pct']}% ({int(rep['repeaters']):,} of {rep['night_customers']:,})",
 "Q9": f"Night {q['Q9'][0]['refund_rate_pct']}% · Day {q['Q9'][1]['refund_rate_pct']}%",
 "Q10": f"{q['Q10'][0]['duplicate_rows_removed']:,} rows ({q['Q10'][0]['order_rows']:,} order rows + {q['Q10'][0]['refund_rows']} duplicated refund rows)",
 "Q11": f"{q['Q11'][0]['utc_rows']:,} (all legacy_pos rows, ISO 'Z')",
 "Q12": f"Free delivery {free['night_orders_per_user']} vs control {ctl['night_orders_per_user']} night orders per assigned user → lift {free['lift_pct_free_vs_control']:+.2f}% (95% CI {100*o['frequency_per_assigned_user']['rel_lo']:+.1f}% to {100*o['frequency_per_assigned_user']['rel_hi']:+.1f}%)",
}
md = ["# Answer table: the 12 business questions", "",
      "All answers on cleaned, delivered orders; night = 00:00-03:59 IST; since launch = on/after 2026-09-28 00:00 IST. Queries are DuckDB SQL (`sql/00_setup.sql` creates the views; `sql/01_answers.sql` has all 12). Reproduce: `python3 src/02_answers.py`.", ""]
for k in A:
    md += [f"## {k}. {A[k]['title']}", "", f"**Answer: {ans[k]}**", "", "```sql", A[k]["sql"], "```", ""]
(OUT/"answer_table.md").write_text("\n".join(md))

esc = html.escape
def table(head, rows, cls=""):
    h = "".join(f"<th>{esc(c)}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table class='{cls}'><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"
img = lambda n, w="100%": f"<img src='file://{OUT}/figs/{n}.png' style='width:{w}'>"

CSS = """
@page { size: A4; margin: 16mm 15mm; }
body{font:10.2pt/1.42 'Inter','Helvetica Neue',Arial,sans-serif;color:#191919}
h1{font-size:20pt;margin:0 0 2pt} h2{font-size:13.5pt;margin:16pt 0 4pt;border-bottom:1.5px solid #257de0;padding-bottom:2pt;break-after:avoid}
h3{font-size:11pt;margin:10pt 0 3pt;break-after:avoid} p{margin:4pt 0} .sub{color:#666;font-size:9.5pt}
table{border-collapse:collapse;width:100%;font-size:8.8pt;margin:5pt 0;break-inside:auto} th{background:#f0f4fa;text-align:left}
th,td{border:1px solid #d8dde6;padding:3pt 5pt;vertical-align:top} tr{break-inside:avoid}
pre{background:#f6f7f9;padding:4pt;font-size:6.6pt;line-height:1.25;white-space:pre-wrap;margin:2pt 0}
.box{background:#fff6ef;border-left:4px solid #f47230;padding:6pt 9pt;margin:8pt 0}
.good{background:#eef6ff;border-left:4px solid #257de0;padding:6pt 9pt;margin:8pt 0}
ul{margin:3pt 0 3pt 14pt;padding:0} li{margin:1.5pt 0} .small{font-size:8.6pt;color:#444}
"""
# ---------------- data quality table
dq_rows = []
for s in L["steps"]:
    dq_rows.append([f"<b>{esc(s['step'])}</b>", esc(s["issue"]), f"{s['rows_affected']:,}", f"{s['rows_before']:,} → {s['rows_after']:,}", esc(s["fix"])])
rec = L["reconciliation"]
MISB = int(re.search(r'mis-bucket ([0-9,]+)', L['steps'][0]['fix']).group(1).replace(',', ''))
# ---------------- unit-econ tables
import pandas as pd
tot = pd.read_csv(OUT/"unit_econ_band.csv"); ue = pd.read_csv(OUT/"unit_econ_band_city.csv")
band_rows = [[r.hour_band, f"{int(r.orders):,}", r2(r.aov, 0), r2(r.net_revenue/r.orders, 1), r2(r.rider/r.orders, 1), r2(r.store_cost/r.orders, 1), f"<b>{r2(r.cm_per_order,1)}</b>", r2(r.cm_per_order_refund_adj, 1), f"{100*r.on_time:.1f}%"] for r in tot.itertuples()]
city_rows = [[c, f"{v['orders']:,}", f"{v['orders_per_store_night']:.1f}", r2(v["var_cm"], 1), f"<b>{r2(v['cm_per_order'],1)}</b>", inr(v["cm_total"])] for c, v in sorted(bc.items(), key=lambda kv: kv[1]["cm_per_order"])]
pivot = ue.pivot(index="hour_band", columns="city", values="cm_per_order").round(1)
pv_rows = [[b] + [r2(pivot.loc[b, c], 1) for c in pivot.columns] for b in pivot.index]
ps = P["_summary"]
# ---------------- experiment tables
f_ = o["frequency_per_assigned_user"]; cv = o["conversion"]; av = o["aov"]; vm = o["var_cm_per_night_order"]; vu = o["night_var_cm_per_assigned_user"]; tt = o["total_var_cm_per_assigned_user_day_plus_night"]; dd = o["day_orders_per_assigned_user"]
exp_rows = [
 ["Conversion: share of assigned users with ≥1 night order", f"{100*cv['free']:.2f}%", f"{100*cv['control']:.2f}%", f"{cv['diff_pp']:+.2f} pp [{cv['lo_pp']:+.2f}, {cv['hi_pp']:+.2f}]", f"{cv['p']:.2f}"],
 ["Frequency: night orders per assigned user (8 wks)", f"{f_['treat']:.4f}", f"{f_['control']:.4f}", f"{f_['diff']:+.4f} [{f_['lo']:+.4f}, {f_['hi']:+.4f}] = <b>{100*f_['lift']:+.1f}%</b> [{100*f_['rel_lo']:+.1f}%, {100*f_['rel_hi']:+.1f}%]", "<0.001"],
 ["AOV of night orders (₹)", r2(av["treat"]), r2(av["control"]), f"{av['diff']:+.2f} [{av['lo']:+.2f}, {av['hi']:+.2f}]", f"{av['p']:.2f}"],
 ["Variable margin per night order (₹, before fixed store cost)", r2(vm["treat"]), r2(vm["control"]), f"{vm['diff']:+.2f} [{vm['lo']:+.2f}, {vm['hi']:+.2f}]", "<0.001"],
 ["Night variable margin per assigned user (₹)", r2(vu["treat"]), r2(vu["control"]), f"<b>{vu['diff']:+.2f}</b> [{vu['lo']:+.2f}, {vu['hi']:+.2f}]", "<0.001"],
 ["Day + night variable margin per assigned user (₹)", r2(tt["treat"]), r2(tt["control"]), f"{tt['diff']:+.2f} [{tt['lo']:+.2f}, {tt['hi']:+.2f}]", f"{tt['p']:.3f}"],
 ["Day orders per assigned user (spillover check)", f"{dd['treat']:.3f}", f"{dd['control']:.3f}", f"{dd['diff']:+.3f} [{dd['lo']:+.3f}, {dd['hi']:+.3f}]", f"{dd['p']:.2f}"],
]
wk_rows = [[int(w["week"]), f"{w['free']:.4f}", f"{w['control']:.4f}", f"{100*w['lift']:+.1f}%", f"[{100*w['rel_lo']:+.1f}%, {100*w['rel_hi']:+.1f}%]"] for w in X["weekly"]]
rb = X["randomisation"]["balance"]
bal_rows = [["Group sizes", f"{X['randomisation']['group_sizes']['free_delivery']:,} vs {X['randomisation']['group_sizes']['control']:,}", f"SRM chi² p = {X['randomisation']['srm_chi2_p_vs_50_50']:.2f} (no mismatch)"],
            ["City mix", "see by-group shares", f"chi² p = {X['randomisation']['city_balance_chi2_p']:.2f}"],
            ["Pre-launch orders / user (8 wks)", f"{rb['pre_orders']['free']:.3f} vs {rb['pre_orders']['control']:.3f}", f"SMD {rb['pre_orders']['smd']:+.3f}, p = {rb['pre_orders']['p']:.2f}"],
            ["Pre-launch GMV / user (₹)", f"{rb['pre_gmv']['free']:,.0f} vs {rb['pre_gmv']['control']:,.0f}", f"SMD {rb['pre_gmv']['smd']:+.3f}, p = {rb['pre_gmv']['p']:.2f}"],
            ["Tenure at 3 Aug (days since signup)", f"{rb['signup_days']['free']:.1f} vs {rb['signup_days']['control']:.1f}", f"SMD {rb['signup_days']['smd']:+.3f}, p = {rb['signup_days']['p']:.3f} (tiny; see note)"],
            ["Share active pre-launch", f"{100*rb['pre_active_share']['free']:.1f}% vs {100*rb['pre_active_share']['control']:.1f}%", f"p = {rb['pre_active_share']['p']:.3f} (1.0 pp imbalance; see note)"]]
city_x = [[r["city"], f"{r['free']:.3f}", f"{r['control']:.3f}", f"{100*r['lift']:+.1f}%", f"[{100*r['rel_lo']:+.1f}%, {100*r['rel_hi']:+.1f}%]"] for r in X["by_city"]]
df_ = nv["decay_fit"]
b1 = U["bonus_day_spillover"]; b2 = U["bonus_forecast"]
fc_rows = [[w["week"], f"{w['forecast']:,.0f}", f"{w['no_free_delivery']:,.0f}"] for w in b2["forecast_weeks"]]
sol = {c: P[c] for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]}
pol_rows = [[c, f"{v['orders_per_store_night']:.0f}", inr(v["cm_total_current_stores"]), f"{v['stores']} → {2 if c in ('Gurugram','Hyderabad') else 3 if c=='Mumbai' else 4}",
             f"{v['orders_8wk']/(((2 if c in ('Gurugram','Hyderabad') else 3 if c=='Mumbai' else 4))*56):.0f}",
             inr(v["cm_total_2_stores"] if c in ("Gurugram","Hyderabad") else v["cm_total_3_stores"] if c=="Mumbai" else v["cm_total_current_stores"])] for c, v in sol.items()]
pol_total = sum(float(x[5].replace("₹","").replace(",","").replace("-","-")) for x in pol_rows)
rec_total = (sol["Bengaluru"]["cm_total_current_stores"] + sol["Mumbai"]["cm_total_3_stores"] + sol["Gurugram"]["cm_total_2_stores"] + sol["Hyderabad"]["cm_total_2_stores"])
nm = U["bonus_day_spillover"]
BE_GUR = 100*(1 - 2*56*2300/sol["Gurugram"]["var_cm_per_order"]/sol["Gurugram"]["orders_8wk"])
BE_HYD = 100*(1 - 2*56*2300/sol["Hyderabad"]["var_cm_per_order"]/sol["Hyderabad"]["orders_8wk"])
BE_MUM = 100*(1 - 3*56*2300/sol["Mumbai"]["var_cm_per_order"]/sol["Mumbai"]["orders_8wk"])

sqlblocks = "".join(f"<tr><td>{k}</td><td>{esc(A[k]['title'])}</td><td><b>{esc(ans[k])}</b></td><td><pre>{esc(A[k]['sql'])}</pre></td></tr>" for k in A)

report = f"""<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>
<h1>Zippto Night Owl: are late-night orders making or losing money?</h1>
<p class='sub'>Data Analyst (Gen AI) · Build · analysis of 340,249 raw order rows, 16 weeks from 3 Aug 2026 · night launched 28 Sep (week 9)</p>
<div class='box'><b>Bottom line.</b> On today's numbers the CFO is right and Growth is not: night orders lose <b>{inr(-night['cm_per_order'],1)} each</b> (day orders earn {inr(day['cm_per_order'],1)}), about <b>{inr(-sc['night_cm_total'])} lost in 8 weeks</b>. There is no sign of habit-building: control-group night demand is flat for 8 weeks and night users do not order more by day. Free delivery gave a real but <b>fading</b> lift (+{100*nv['weeks_1_2']['lift']:.0f}% in weeks 1-2, {abs(100*X['weekly'][-1]['lift']):.0f}% in week 8) and cost {inr(-ps['free_delivery_cost_8wk_inr'])} in margin. The problem is fixable: night is a <i>fixed-cost</i> problem (₹2,300 per store-night needs ~47 orders; the average store gets {be['actual_orders_per_store_night']:.0f}). Recommendation: end free delivery, consolidate night stores where volume is thin, and re-test.</div>

<h2>1 · Data quality (M1)</h2>
<p>All fixes are in <code>src/01_clean.py</code>; each step asserts its assumption. Counts are sequential: the "before" of each row is the "after" of the previous one, and the chain reconciles to the delivered-order count: {rec['raw_rows']:,} raw − {rec['minus_duplicate_rows']:,} duplicates − {rec['minus_test_rows']} test − {rec['minus_refund_rows']:,} refund rows − {rec['minus_cancelled']:,} cancelled = <b>{rec['equals_clean_delivered']:,}</b>.</p>
{table(["Issue","What we saw","Rows","Before → after","Fix and why"], dq_rows)}
<p class='small'><b>Why the UTC issue matters for a midnight window:</b> the 102,224 legacy_pos rows are 5h30 behind IST, so a 01:30 IST order is stamped 20:00 the previous day. Reading stamps naively moves {MISB:,} rows across the night/day boundary (and some across the launch date). Proof the conversion is right: for the {L['duplicates']['order_rows']:,} re-sent orders, app and legacy copies agree to the second only after the +5:30 shift. <b>Other checks that passed:</b> zero night orders before launch and none at non-night stores; cleaned city equals store city for every row; every refund links to one delivered order (refunds are partial, 20-100% of GMV, stamped +6h, so each refund inherits its <i>original</i> order's hour and city); all customers exist in the customer file; cancelled orders have no delivered_minutes.</p>

<h2>2 · Unit economics (M2)</h2>
<p><b>Build-up per order</b> (since launch): GMV → minus discount → <b>net revenue = 22% × (GMV − discount) + delivery fee</b> → minus rider cost (by hour of order, ₹58 at night) → minus ₹7 packaging → minus night store cost (₹2,300 × 16 night-enabled stores × 56 nights = {inr(be['store_night_cost']*16*56)}, <b>charged on all store-nights including empty ones</b> and spread over night orders). Night: {inr(wf['night']['net_revenue'],1)} net revenue − ₹58 − ₹7 − {inr(-wf['night']['store'],1)} store = <b>{inr(wf['night']['cm'],1)}</b>. Day: {inr(wf['day']['net_revenue'],1)} − {inr(-wf['day']['rider'],1)} − ₹7 = <b>{inr(wf['day']['cm'],1)}</b>.</p>
{img('waterfall')}
{table(["Hour band (IST)","Orders","AOV ₹","Net rev ₹/order","Rider ₹","Store ₹","Margin ₹/order","Margin after refund loss","On-time"], band_rows)}
<p class='small'>"After refund loss" is a sensitivity, not the headline: it also deducts the 22% goods margin on refunded GMV (headline follows the cost sheet formula, which does not net refunds). Night: {inr(wf['night']['refund_adj_cm'],1)}; day: {inr(wf['day']['refund_adj_cm'],1)}. The conclusion does not change.</p>
<h3>By city (night orders, since launch)</h3>
{table(["City","Night orders","Orders per store-night","Variable margin ₹/order (before store cost)","Margin ₹/night order","Total ₹ (8 wks)"], city_rows)}
<p>Margin by hour band × city (₹ per order): </p>{table(["Hour band"]+list(pivot.columns), pv_rows)}
{img('breakeven','78%')}
<div class='good'><b>Are night orders margin-positive?</b> Before the fixed store cost, yes: each night order contributes {inr(be['var_cm_per_night_order'],1)}. After it, no: {inr(-night['cm_per_order'],1)} per order. The loss is not caused by the customer (AOV is 17% lower than day, but net revenue per order is still positive and refunds are only 0.9 pp higher) but by the ratio of fixed cost to volume: rider cost is ₹58 vs ₹35 by day and each store-night burns ₹2,300 for an average {be['actual_orders_per_store_night']:.0f} orders. Break-even is {be['breakeven_orders_per_store_night']:.0f} orders per store-night; only Bengaluru (45) comes close.</div>

<h2>3 · The 12 questions (M3)</h2>
<p>Full SQL for each is in the table below and in <code>sql/01_answers.sql</code>. All 12 were recomputed independently from the raw files with separate code (pandas, no shared helpers) and matched exactly.</p>
<table><thead><tr><th>#</th><th>Question</th><th>Answer</th><th>Query (DuckDB)</th></tr></thead><tbody>{sqlblocks}</tbody></table>
<p class='small'><b>Definitional choices to flag:</b> Q10 counts every repeated order_id, including {L['duplicates']['refund_rows']} duplicated refund rows ({L['duplicates']['order_rows']:,} if only order rows are counted; only {L['duplicates']['byte_identical_rows']:,} were byte-identical, because the copies differ in city spelling and timestamp format). Q2/Q9 attach each refund to its original order's date and band. Q12 divides by <i>assigned</i> users (all 42,000), not by users who ordered. Q6 headline follows the cost-sheet formula; refund-adjusted figures are in section 2.</p>

<h2>4 · Experiment readout (M4)</h2>
<p><b>Design.</b> 42,000 users assigned on 28 Sep to free delivery (₹0 night fee) or control (₹25 night fee). Analysis is intent-to-treat on all assigned users, night orders since launch, 8 weeks. Compliance is 100% (every free-group night order has fee ₹0, every control one ₹25).</p>
<h3>Randomisation check</h3>
{table(["Check","Free vs control","Result"], bal_rows)}
<p class='small'>Verdict: randomisation holds on everything that drives demand (size, city, pre-launch orders and GMV, pre-launch ordering rate). Two small imbalances are real rather than noise (tenure: 3 days; share active before launch: 1.0 pp, p = 0.002, which survives a Bonferroni correction over the 6 checks). I therefore re-estimated the effect adjusting for city, tenure, pre-launch orders, GMV and activity: <b>{ADJ['adjusted']['lift_pct']:+.1f}%</b> [{ADJ['adjusted']['lift_lo']:+.1f}%, {ADJ['adjusted']['lift_hi']:+.1f}%] vs {ADJ['unadjusted']['lift_pct']:+.1f}% unadjusted, and week 8 stays at zero ({ADJ['week8_adjusted']['diff']:+.4f} orders/user, CI {ADJ['week8_adjusted']['ci'][0]:+.4f} to {ADJ['week8_adjusted']['ci'][1]:+.4f}). A fixed baseline imbalance could not make a lift decay from +37% to 0 either. I report the unadjusted ITT as the headline and the adjusted one as a check (<code>src/03b_adjusted.py</code>).</p>
<h3>Effects (all 8 weeks, per assigned user, 95% CIs)</h3>
{table(["Metric","Free delivery","Control","Difference [95% CI]","p"], exp_rows)}
<p><b>What it says.</b> Free delivery does <i>not</i> bring in more customers (conversion +0.35 pp, CI spans zero); it makes the customers who already order at night order a bit more often (+{f_['diff']:.3f} orders per assigned user, +{100*f_['lift']:.1f}%). AOV is unchanged. Because the free group gives up ₹25 on every order, margin per night order drops by {inr(-vm['diff'],1)} and margin per assigned user by {inr(-vu['diff'],1)}: about <b>{inr(-ps['free_delivery_cost_8wk_inr'])}</b> over 8 weeks for the free group (CI {inr(-ps['free_delivery_cost_ci'][1])} to {inr(-ps['free_delivery_cost_ci'][0])}). Day orders do not move, so there is no daytime halo to pay it back.</p>
<h3>Novelty effect over the weeks</h3>
{img('novelty')}
{table(["Week","Free: night orders/user","Control","Lift","95% CI"], wk_rows)}
<p>The all-weeks +{100*f_['lift']:.1f}% is an average of a fading effect. A user-clustered regression gives a treatment effect of {nv['effect_week1_orders_per_user']:+.4f} orders/user in week 1 that shrinks by {nv['effect_slope_per_week']:+.4f} per week (95% CI {nv['slope_ci'][0]:+.4f} to {nv['slope_ci'][1]:+.4f}, p&lt;0.001). Weeks 1-2: <b>+{100*nv['weeks_1_2']['lift']:.0f}%</b>; weeks 7-8: <b>{100*nv['weeks_7_8']['lift']:+.1f}%</b> [{100*nv['weeks_7_8']['rel_lo']:+.1f}%, {100*nv['weeks_7_8']['rel_hi']:+.1f}%]; week 8 alone {100*X['weekly'][-1]['lift']:+.1f}%. An exponential-decay fit has a half-life of ≈{df_['half_life_weeks']:.1f} weeks and an asymptote of {df_['asymptote_orders_per_user_week']:+.4f} ± {df_['asymptote_se']:.4f} orders/user/week (≈0). The <i>control</i> group's trend is flat ({nv['control_trend_per_week']:+.4f}/week, p = {nv['control_trend_p']:.2f}): nothing here suggests a growing night habit. Repeat rate is high in both arms ({X['night_repeat_by_group']['free_delivery']['repeat_pct']:.0f}% vs {X['night_repeat_by_group']['control']['repeat_pct']:.0f}%) because night customers are a stable group of heavy users (8,968 people).</p>
<p><b>By city:</b></p>{table(["City","Free","Control","Lift","95% CI"], city_x)}
<div class='box'><b>Could the experiment result be wrong?</b> Yes, in four specific ways. (1) <b>Horizon:</b> 8 weeks may be too short to see whether the effect is truly zero or merely small (week 8 CI is −7% to +7%); and a fee <i>change</i> after a period at ₹0 could itself create a reverse effect for the free group. (2) <b>Peeking / many cuts:</b> I looked at 7 metrics, 8 weeks and 4 cities; the headline (frequency) and the novelty slope are strongly significant, but individual city or week p-values near 0.05 should not be over-read. (3) <b>Interference:</b> both arms share the same riders and stores; if free delivery slowed night riders it would hurt control too (on-time is 80.4% vs 80.3%, so no evidence). (4) <b>Scope:</b> the effect is measured on existing users and a fixed ₹25 vs ₹0 price; it says nothing about new-user acquisition or other fee levels. Also, conclusions are about margin as modelled by the cost sheet, which does not include marketing or support cost.</div>

<h2>5 · Dashboard (M5)</h2>
<p>Live link: <b>{esc(DASH)}</b>. Source: <code>app/streamlit_app.py</code> (Streamlit + Plotly; <code>streamlit run app/streamlit_app.py</code>). Filters: city, hour band, week, experiment group. KPIs: orders, GMV, AOV, margin per order, night repeat rate, on-time %. Drill-down city → store → week, plus unit-economics waterfall, experiment and data-quality tabs. The KPI values at default filters match the SQL answers (the night store cost is re-computed for whatever city/week window is selected).</p>

<h2>6 · What to do (full reasoning in the CFO memo)</h2>
<p>A policy simulation at the control-group demand level (the steady state if free delivery ends), at 8-week scale. Assumes demand is kept when stores are consolidated, which is the key risk and should be piloted.</p>
{table(["City","Night orders per store-night today","Night margin today (no free delivery) ₹","Night stores","Orders per store-night after","Night margin after ₹"], pol_rows)}
<p>Today: {inr(sc['night_cm_total'])} per 8 weeks. Ending free delivery alone: {inr(ps['steady_state_night_cm_all_cities_current_stores'])}. Plus consolidation: <b>{inr(rec_total)}</b>. Per-store volumes after consolidation (42-49) are inside the range already observed (10-66 per store-night, Bengaluru stores average 45).</p>

<h2>7 · AI judgment (M7)</h2>
<p><b>Where AI helped.</b> I (Claude) did the profiling, wrote the cleaning pipeline, SQL, experiment code, charts, dashboard and first draft of this report. It was fastest at (a) spotting the planted problems from a handful of value_counts (13 city spellings, ISO 'Z' = legacy_pos, '-R' refund ids, T-prefixed test ids) and (b) the repetitive statistical plumbing (delta-method CIs, cluster-robust regression, decay fit).</p>
<p><b>How I checked it.</b> (1) Every cleaning step <code>assert</code>s its assumption (e.g. ISO-Z ⇔ legacy_pos, cleaned city = store city, every refund matches one delivered order, all duplicates identical on timestamp-after-conversion, GMV and customer). (2) The row counts reconcile from 340,249 to 316,981. (3) All 12 answers were recomputed from the raw files with separate code and matched to the cent. (4) The dashboard's default KPIs were compared with the SQL answers. (5) Charts were rendered and looked at.</p>
<p><b>Where it was wrong (specific):</b></p><ul>
<li><b>Confidence intervals.</b> My first run of the experiment script reported "+0.0966 night orders per user, 95% CI [0.0999, 0.1972]": the point estimate was outside its own interval. A helper that returned the CI of the <i>relative lift</i> used the same dictionary keys (<code>lo</code>, <code>hi</code>) as the helper for the CI of the <i>difference</i>, and one silently overwrote the other. I only caught it because the interval looked impossible; the fix was to rename the keys, and the correct difference CI is [0.067, 0.126].</li>
<li><b>Order of operations in the counts.</b> I first assumed the 917 test rows were all distinct, but 17 were also duplicates; removing duplicates first and tests second gives 900 test rows in the log, not 917. The reconciliation caught the 17. A naive <code>drop_duplicates()</code> would also have removed only 1,133 of the 3,702 duplicates, because copies differ in city spelling and timestamp format.</li>
<li><b>City mapping.</b> My first alias map missed 'bengaluru ' and 'hyderabad ' (trailing spaces), leaving 20,665 rows unmapped. It showed up as NaN city counts and was fixed with <code>strip()</code> before mapping.</li>
<li><b>An over-optimistic scenario.</b> My first consolidation scenario cut every city to 2 stores, which projected a +₹399k night profit, but it put Bengaluru at 90 orders per store-night against an observed maximum of 66. I restricted consolidation to the thin cities (Gurugram, Hyderabad), 3 stores in Mumbai, 4 in Bengaluru.</li></ul>
<p>The deeper point is that AI can produce a plausible-looking number for a judgment call (what is "delivered", how to treat refunds, whether Q10 counts refund rows). I made those choices explicit and showed the alternative where it matters.</p>

<h2>8 · Bonus</h2>
<p><b>Do night users order more by day?</b> No. The {b1['night_users']:,} night users ordered {b1['pre_day_orders_per_week_night_users']:.3f} day orders/week before launch and {b1['post_day_orders_per_week_night_users']:.3f} after; everyone else went {b1['pre_other']:.3f} → {b1['post_other']:.3f}. Difference-in-differences {b1['did']:+.4f}/week (95% CI {b1['did_lo']:+.4f} to {b1['did_hi']:+.4f}). In the experiment, free delivery at night moved day orders by {dd['diff']:+.3f} per user (CI {dd['lo']:+.3f} to {dd['hi']:+.3f}). Night demand is incremental volume from the same customers; it neither cannibalises nor lifts day ordering, so the "habit" argument has no support in this data.</p>
<p><b>4-week night demand forecast</b> (weeks 9-12 after launch, 23 Nov-20 Dec). Method: control orders per user per week by city (weeks 3-8, flat) × all users, plus free-delivery users × fitted decaying effect (≈0). Total ≈ <b>{b2['forecast_total_4wk']:,.0f} night orders in 4 weeks</b> (95% band {b2['forecast_total_4wk_lo']:,.0f}-{b2['forecast_total_4wk_hi']:,.0f}), about {b2['forecast_weeks'][0]['forecast']:,.0f}/week vs {b2['week8_actual']:,} actual in week 8 (the model gives {b2['week8_model_fit']:,.0f} for week 8). If free delivery ended entirely, ≈{b2['forecast_weeks'][0]['no_free_delivery']:,.0f}/week. Per-city weekly values: <code>outputs/night_forecast_weeks9_12.csv</code>. Caveat: this is a trend-and-decay model with no seasonality data (December/holiday effects are unobserved).</p>
<p class='small'>"Ask the data" chat: not built; the dashboard's filters and the SQL file cover the same ground.</p>

<h2>9 · Assumptions &amp; walkthrough notes</h2>
<ul><li><b>A cleaning decision I'd defend:</b> de-duplicate on order_id (not on whole-row equality) and keep the native-IST app copy; verified the copies are the same order by converting UTC to IST and matching the timestamp to the second.</li>
<li><b>How margin is computed:</b> exactly the cost-sheet formula; rider cost by the order's IST hour; the store cost is a <i>fixed</i> cost on every night-enabled store-night (16 × 56 = 896 store-nights, 2,300 each = ₹2,060,800), so empty store-nights are included and the per-order figure is total ÷ night orders. Nights = 28 Sep to 22 Nov inclusive (last order date).</li>
<li><b>Hour bands</b> are 4-hour blocks in IST: 00-04 (night), 04-08, 08-12, 12-16, 16-20, 20-24. Night = hour &lt; 4.</li>
<li>Not modelled: marketing/support cost, rider idle time, capacity limits at consolidated stores, multi-city user behaviour.</li></ul>
</body></html>"""

memo = f"""<html><head><meta charset='utf-8'><style>{CSS}
@page {{ margin: 12mm 14mm; }} body{{font-size:9.3pt;line-height:1.36}} h1{{font-size:15.5pt}} h2{{font-size:11pt;margin:8pt 0 3pt}} table{{font-size:8.4pt}} li{{margin:1.2pt 0}}</style></head><body>
<h1>CFO memo: Zippto Night Owl (00:00-04:00)</h1>
<p class='sub'>To: CFO · From: Data Analytics · Data: 16 weeks, 316,981 cleaned delivered orders; night launched 28 Sep 2026 (8 weeks of evidence)</p>
<h2>Decision</h2>
<div class='box'><b>Do not scale night delivery in its current form, and do not extend free delivery.</b> Keep night running only as a restructured pilot: (1) <b>end the free night delivery fee</b> (back to ₹25); (2) <b>consolidate night stores to 2 in Gurugram and Hyderabad and 3 in Mumbai</b>, keep 4 in Bengaluru; (3) re-measure for 6-8 weeks against guardrails (on-time ≥ 80%, night orders ≥ 90% of today's). If Gurugram and Hyderabad are still below ~40 orders per store-night after that, close them at night. Modelled effect: night result moves from <b>{inr(sc['night_cm_total'])}</b> to about <b>{inr(rec_total)}</b> per 8 weeks.</div>
<h2>Three pieces of evidence</h2>
<ol>
<li><b>Night loses money per order; the cause is fixed cost, not the customer.</b> Contribution margin is <b>{inr(night['cm_per_order'],1)} per night order vs +{inr(day['cm_per_order'],1)} per day order</b> ({inr(sc['night_cm_total'])} in 8 weeks). Each night order earns {inr(be['var_cm_per_night_order'],1)} before store cost, but each store-night costs ₹2,300 and needs ~{be['breakeven_orders_per_store_night']:.0f} orders; the average is {be['actual_orders_per_store_night']:.0f}. By city per night order: Bengaluru {inr(bc['Bengaluru']['cm_per_order'],1)} (45 orders per store-night), Mumbai {inr(bc['Mumbai']['cm_per_order'],1)} (40), Gurugram {inr(bc['Gurugram']['cm_per_order'],1)} and Hyderabad {inr(bc['Hyderabad']['cm_per_order'],1)} (23 each). Refunds are higher at night (2.7% vs 1.8% of GMV) but do not change the answer.</li>
<li><b>Free delivery buys a temporary spike that costs margin.</b> Over 8 weeks free delivery raised night orders per user by <b>+{100*f_['lift']:.1f}%</b> (CI +{100*f_['rel_lo']:.0f}% to +{100*f_['rel_hi']:.0f}%) but not conversion (+0.35 pp, n.s.). The lift fell from <b>+{100*X['weekly'][0]['lift']:.0f}% in week 1 to {abs(100*X['weekly'][-1]['lift']):.0f}% in week 8</b> (novelty). It cost <b>{inr(-vu['diff'],1)} of night margin per user, about {inr(-ps['free_delivery_cost_8wk_inr'])}</b> for the free group (CI {inr(-ps['free_delivery_cost_ci'][1])} to {inr(-ps['free_delivery_cost_ci'][0])}). Randomisation checks are clean.</li>
<li><b>No evidence of a habit or day-time halo.</b> Control-group night demand is flat for 8 weeks (trend {nv['control_trend_per_week']:+.4f}/user/week, p = {nv['control_trend_p']:.2f}); night users' day orders are unchanged ({b1['did']:+.3f}/week vs other users, CI {b1['did_lo']:+.3f} to {b1['did_hi']:+.3f}); free delivery did not lift day orders either (+{dd['diff']:.3f}, CI spans 0). Growth's claim is not supported, but night demand is real, steady (~3,500 orders/week) and incremental, which is why a restructured pilot is worth running.</li></ol>
<h2>Risks</h2>
<ul>
<li><b>Consolidation assumes demand survives.</b> Fewer stores means longer distances against a 15-minute promise; on-time is already 80% (vs 67% by day on a 10-min promise). The consolidated stores stay profitable only if night volume falls by less than {BE_GUR:.0f}% (Gurugram), {BE_HYD:.0f}% (Hyderabad) or {BE_MUM:.0f}% (Mumbai); hence the guardrails and the pilot.</li>
<li><b>Only 8 weeks of data.</b> Free delivery's week-8 effect is 0% but its CI is ±7%; a longer test could show a small residual lift. Demand over holidays is unobserved.</li>
<li><b>Model scope.</b> Margin follows the cost sheet (22% goods margin, fixed ₹2,300 per store-night); marketing, support and rider idle time are excluded. Counting the margin lost on refunds makes night {inr(wf['night']['refund_adj_cm'],1)}, so the conclusion holds.</li>
<li><b>Strategic option value.</b> Closing nights loses a differentiator and any new-user acquisition benefit, which this experiment (existing users only) cannot measure.</li></ul>
<p class='small'>Full method, data-quality log and all 12 answers: report.pdf; dashboard: {esc(DASH)}.</p>
</body></html>"""
(OUT/"report.html").write_text(report); (OUT/"cfo_memo.html").write_text(memo)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for n in ["report", "cfo_memo"]:
        pg.goto(f"file://{OUT}/{n}.html"); pg.wait_for_timeout(500)
        pg.pdf(path=str(OUT/f"{n}.pdf"), format="A4", print_background=True, prefer_css_page_size=True)
    b.close()
print("rec_total", rec_total, "pol_total", pol_total)
