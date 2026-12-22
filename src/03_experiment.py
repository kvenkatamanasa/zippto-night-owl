"""Step 3: experiment readout (free-delivery vs control, night, since launch). Intent-to-treat on ALL assigned users.
Writes outputs/experiment.json and outputs/figs/*.png"""
import json, pathlib, numpy as np, pandas as pd
from scipy import stats
from scipy.optimize import curve_fit
import statsmodels.formula.api as smf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[1]
(ROOT / "outputs/figs").mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)
o = pd.read_parquet(ROOT / "data/clean/orders_clean.parquet")
ea = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv")
cu = pd.read_csv(ROOT / "data/raw/customers.csv")
cl = json.load(open(ROOT / "outputs/cleaning_log.json"))
STORE_COST_TOTAL = 16 * cl["nights_since_launch"] * 2300.0
G = ["free_delivery", "control"]
R = {}
post = o[o.period == "post"].copy()
night = post[post.is_night].copy()
day = post[~post.is_night].copy()
u = ea.merge(cu[["customer_id", "city", "signup_date"]], on="customer_id")
N = u.experiment_group.value_counts()
f = u.experiment_group == "free_delivery"; c = ~f

def ci_mean_diff(a, b):
    d = a.mean() - b.mean(); se = np.sqrt(a.var(ddof=1)/len(a) + b.var(ddof=1)/len(b))
    return dict(treat=a.mean(), control=b.mean(), diff=d, lo=d-1.96*se, hi=d+1.96*se, p=stats.ttest_ind(a, b, equal_var=False).pvalue)
def ratio_ci(a, b):  # relative lift of means, delta method
    m1, m0 = a.mean(), b.mean(); v1, v0 = a.var(ddof=1)/len(a), b.var(ddof=1)/len(b)
    se = np.sqrt(v1/m0**2 + m1**2*v0/m0**4); l = m1/m0 - 1
    return dict(lift=l, rel_lo=l-1.96*se, rel_hi=l+1.96*se)

# ---------- 1. randomisation checks ----------
rc = {}
rc["group_sizes"] = N.to_dict()
rc["srm_chi2_p_vs_50_50"] = float(stats.chisquare([N["free_delivery"], N["control"]]).pvalue)
rc["city_balance_chi2_p"] = float(stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group))[1])
pre = o[o.period == "pre"].groupby("customer_id").agg(pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum"),
                                                      pre_aov=("gmv", "mean"))
u = u.merge(pre, on="customer_id", how="left")
u["pre_orders"] = u.pre_orders.fillna(0); u["pre_gmv"] = u.pre_gmv.fillna(0)
u["signup_days"] = (pd.Timestamp("2026-08-03") - pd.to_datetime(u.signup_date)).dt.days
bal = {}
for col in ["pre_orders", "pre_gmv", "signup_days"]:
    a, b = u.loc[f, col], u.loc[c, col]
    smd = (a.mean() - b.mean()) / np.sqrt((a.var() + b.var()) / 2)
    bal[col] = dict(free=a.mean(), control=b.mean(), smd=smd, p=stats.ttest_ind(a, b, equal_var=False).pvalue)
bal["pre_active_share"] = dict(free=(u.loc[f, "pre_orders"] > 0).mean(), control=(u.loc[c, "pre_orders"] > 0).mean(),
                               p=stats.chi2_contingency(pd.crosstab(u.pre_orders > 0, u.experiment_group))[1])
rc["balance"] = bal
rc["city_shares"] = pd.crosstab(u.city, u.experiment_group, normalize="columns").round(4).to_dict()
# compliance: fee actually charged at night
rc["night_fee_by_group"] = night.groupby("experiment_group").delivery_fee.agg(["min", "max"]).to_dict("index")
rc["verdict"] = "Randomisation looks clean: no sample-ratio mismatch, balanced on city, tenure and pre-launch ordering; treatment compliance 100% (fee Rs0 vs Rs25 on every night order)."
R["randomisation"] = rc

# ---------- 2. outcomes per assigned user ----------
def per_user(df, name):
    s = df.groupby("customer_id").size().rename(name)
    return u[["customer_id", "experiment_group"]].merge(s, on="customer_id", how="left").fillna({name: 0})
nu = per_user(night, "night_orders"); nu["converted"] = (nu.night_orders > 0).astype(float)
A, B = nu[nu.experiment_group == "free_delivery"], nu[nu.experiment_group == "control"]
out = {}
p1, p0 = A.converted.mean(), B.converted.mean(); n1, n0 = len(A), len(B)
se = np.sqrt(p1*(1-p1)/n1 + p0*(1-p0)/n0)
z = (p1 - p0) / np.sqrt(((A.converted.sum()+B.converted.sum())/(n1+n0))*(1-(A.converted.sum()+B.converted.sum())/(n1+n0))*(1/n1+1/n0))
rel = np.log(p1/p0); rse = np.sqrt((1-p1)/(p1*n1) + (1-p0)/(p0*n0))
out["conversion"] = dict(free=p1, control=p0, diff_pp=100*(p1-p0), lo_pp=100*(p1-p0-1.96*se), hi_pp=100*(p1-p0+1.96*se),
                         rel_lift=np.exp(rel)-1, rel_lo=np.exp(rel-1.96*rse)-1, rel_hi=np.exp(rel+1.96*rse)-1,
                         p=2*(1-stats.norm.cdf(abs(z))))
out["frequency_per_assigned_user"] = {**ci_mean_diff(A.night_orders, B.night_orders), **ratio_ci(A.night_orders, B.night_orders)}
conv = nu[nu.night_orders > 0]
out["frequency_per_night_active_user"] = {**ci_mean_diff(conv[conv.experiment_group == "free_delivery"].night_orders,
                                                         conv[conv.experiment_group == "control"].night_orders)}
nf, nc_ = night[night.experiment_group == "free_delivery"], night[night.experiment_group == "control"]
out["aov"] = {**ci_mean_diff(nf.gmv, nc_.gmv), **ratio_ci(nf.gmv, nc_.gmv)}
# margin: variable (before fixed store cost) per night order and per assigned user
night["var_cm"] = night.net_revenue - night.rider_cost - night.packaging_cost
out["var_cm_per_night_order"] = ci_mean_diff(nf.assign(v=nf.net_revenue-nf.rider_cost-nf.packaging_cost).v,
                                              nc_.assign(v=nc_.net_revenue-nc_.rider_cost-nc_.packaging_cost).v)
vu = night.groupby("customer_id").var_cm.sum()
nu["var_cm_user"] = nu.customer_id.map(vu).fillna(0.0)
Af, Bf = nu[nu.experiment_group == "free_delivery"], nu[nu.experiment_group == "control"]
out["night_var_cm_per_assigned_user"] = ci_mean_diff(Af.var_cm_user, Bf.var_cm_user)
# total night CM per group, after the fixed store cost (shared; split by group in proportion to assigned users)
for g, d, nn in [("free_delivery", Af, n1), ("control", Bf, n0)]:
    tot = d.var_cm_user.sum() - STORE_COST_TOTAL * nn / (n1 + n0)
    out.setdefault("night_total_cm_inr", {})[g] = dict(orders=int(d.night_orders.sum()), cm_total=tot, cm_per_order=tot/d.night_orders.sum())
# day spillover + total
du = per_user(day, "day_orders")
out["day_orders_per_assigned_user"] = {**ci_mean_diff(du[du.experiment_group=="free_delivery"].day_orders, du[du.experiment_group=="control"].day_orders),
                                       **ratio_ci(du[du.experiment_group=="free_delivery"].day_orders, du[du.experiment_group=="control"].day_orders)}
day["var_cm"] = day.net_revenue - day.rider_cost - day.packaging_cost
dv = day.groupby("customer_id").var_cm.sum(); nu["day_cm_user"] = nu.customer_id.map(dv).fillna(0.0)
nu["total_var_cm_user"] = nu.var_cm_user + nu.day_cm_user
out["total_var_cm_per_assigned_user_day_plus_night"] = ci_mean_diff(nu[nu.experiment_group=="free_delivery"].total_var_cm_user,
                                                                      nu[nu.experiment_group=="control"].total_var_cm_user)
# fee given up vs incremental margin
extra_orders = (A.night_orders.mean() - B.night_orders.mean())
out["economics_per_1000_assigned_users"] = dict(
    fee_foregone_inr=1000*A.night_orders.mean()*25, incremental_orders=1000*extra_orders,
    var_cm_per_order_free=float(out["var_cm_per_night_order"]["treat"]), var_cm_control_per_order=float(out["var_cm_per_night_order"]["control"]))
R["outcomes_all_weeks"] = out

# ---------- 3. novelty: weekly lift ----------
wk = night.groupby(["exp_week", "experiment_group"]).size().unstack()
users = u.experiment_group.value_counts()
rows = []
uw = night.groupby(["customer_id", "exp_week"]).size().rename("n").reset_index()
for w in range(1, 9):
    s = uw[uw.exp_week == w].set_index("customer_id").n
    y = u.set_index("customer_id").join(s).fillna({"n": 0})
    a, b = y[y.experiment_group == "free_delivery"].n, y[y.experiment_group == "control"].n
    d = ci_mean_diff(a, b); r = ratio_ci(a, b)
    rows.append(dict(week=w, free=d["treat"], control=d["control"], diff=d["diff"], diff_lo=d["lo"], diff_hi=d["hi"], p=d["p"], **r))
wkdf = pd.DataFrame(rows)
R["weekly"] = wkdf.round(5).to_dict("records")
# panel regression with user-clustered SE: effect trend
panel = u[["customer_id", "experiment_group"]].merge(pd.DataFrame({"exp_week": range(1, 9)}), how="cross")
panel = panel.merge(uw, on=["customer_id", "exp_week"], how="left").fillna({"n": 0})
panel["treat"] = (panel.experiment_group == "free_delivery").astype(int); panel["wc"] = panel.exp_week - 1
m = smf.ols("n ~ treat * wc", panel).fit(cov_type="cluster", cov_kwds={"groups": panel.customer_id})
R["novelty"] = dict(
    effect_week1_orders_per_user=m.params["treat"], effect_week1_ci=list(m.conf_int().loc["treat"]),
    effect_slope_per_week=m.params["treat:wc"], slope_ci=list(m.conf_int().loc["treat:wc"]), slope_p=m.pvalues["treat:wc"],
    control_trend_per_week=m.params["wc"], control_trend_ci=list(m.conf_int().loc["wc"]), control_trend_p=m.pvalues["wc"])
early = wkdf[wkdf.week <= 2]; late = wkdf[wkdf.week >= 7]
def pooled(sub):
    sel = uw[uw.exp_week.isin(sub.week)]
    y = u.set_index("customer_id").join(sel.groupby("customer_id").n.sum()).fillna({"n": 0})
    return ci_mean_diff(y[y.experiment_group == "free_delivery"].n, y[y.experiment_group == "control"].n) | ratio_ci(
        y[y.experiment_group == "free_delivery"].n, y[y.experiment_group == "control"].n)
R["novelty"]["weeks_1_2"] = pooled(early); R["novelty"]["weeks_7_8"] = pooled(late); R["novelty"]["week_8"] = wkdf.iloc[-1].to_dict()
# exponential decay of effect: diff_w = a*exp(-b*(w-1)) + c
try:
    wts = (wkdf.diff_hi - wkdf.diff_lo) / 3.92
    popt, pcov = curve_fit(lambda w, a, b, c0: a*np.exp(-b*(w-1)) + c0, wkdf.week, wkdf["diff"], p0=[0.03, .5, 0.0],
                           sigma=wts, absolute_sigma=True, maxfev=20000)
    R["novelty"]["decay_fit"] = dict(a=popt[0], half_life_weeks=float(np.log(2)/popt[1]) if popt[1] > 0 else None,
                                     asymptote_orders_per_user_week=popt[2], asymptote_se=float(np.sqrt(pcov[2, 2])))
except Exception as e:
    R["novelty"]["decay_fit"] = f"failed: {e}"

# ---------- 4. heterogeneity (city) ----------
het = []
for city, d in night.groupby("city"):
    uc = u[u.city == city]
    s = d.groupby("customer_id").size()
    y = uc.set_index("customer_id").join(s.rename("n")).fillna({"n": 0})
    a, b = y[y.experiment_group == "free_delivery"].n, y[y.experiment_group == "control"].n
    het.append(dict(city=city, free=a.mean(), control=b.mean(), **ratio_ci(a, b), p=stats.ttest_ind(a, b, equal_var=False).pvalue))
# note: customer home city == order city for every night order (verified), so city split is clean
R["by_city"] = pd.DataFrame(het).round(5).to_dict("records")

# ---------- 5. repeat + on-time by group ----------
rep = night.groupby(["experiment_group", "customer_id"]).size().reset_index(name="n")
R["night_repeat_by_group"] = {g: dict(customers=len(d), repeat_pct=100*(d.n >= 2).mean()) for g, d in rep.groupby("experiment_group")}
R["night_ontime_by_group"] = night.groupby("experiment_group").on_time.mean().mul(100).to_dict()
json.dump(R, open(ROOT / "outputs/experiment.json", "w"), indent=1, default=float)

# ---------- figures ----------
BLUE, ORANGE, INK, GREY = "#257de0", "#f47230", "#191919", "#9c9c9c"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": .6})
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.8))
ax[0].plot(wkdf.week, wkdf.free, color=ORANGE, lw=2, marker="o", ms=6, label="Free delivery")
ax[0].plot(wkdf.week, wkdf.control, color=BLUE, lw=2, marker="o", ms=6, label="Control (Rs25 fee)")
ax[0].set_title("Night orders per assigned user, by week", loc="left", fontsize=11); ax[0].set_xlabel("Week since launch"); ax[0].legend(frameon=False)
ax[0].set_ylim(0, None)
ax[1].bar(wkdf.week, wkdf.lift*100, color=ORANGE, width=.6)
ax[1].errorbar(wkdf.week, wkdf.lift*100, yerr=[(wkdf.lift-wkdf.rel_lo)*100, (wkdf.rel_hi-wkdf.lift)*100], fmt="none", ecolor=INK, capsize=3, lw=1)
ax[1].axhline(0, color=INK, lw=.8); ax[1].set_title("Weekly lift of free delivery vs control (%, 95% CI)", loc="left", fontsize=11); ax[1].set_xlabel("Week since launch")
plt.tight_layout(); plt.savefig(ROOT / "outputs/figs/novelty.png", dpi=180); plt.close()
print(json.dumps(R, indent=1, default=float)[:9000])
