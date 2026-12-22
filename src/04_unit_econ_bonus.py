"""Step 4: unit economics (M2) by hour band x city, scenarios, bonus (day spillover, 4-week night forecast), dashboard data."""
import json, pathlib, numpy as np, pandas as pd
from scipy import stats
ROOT = pathlib.Path(__file__).resolve().parents[1]
o = pd.read_parquet(ROOT/"data/clean/orders_clean.parquet")
cl = json.load(open(ROOT/"outputs/cleaning_log.json")); ex = json.load(open(ROOT/"outputs/experiment.json"))
NIGHTS, STORE_NIGHT = cl["nights_since_launch"], 2300.0
stores = pd.read_csv(ROOT/"data/raw/stores.csv"); ns_city = stores[stores.night_enabled].groupby("city").size()
o["var_cm"] = o.net_revenue - o.rider_cost - o.packaging_cost
o["refund_margin_loss"] = 0.22 * o.refund_amt   # sensitivity: lose the 22% goods margin on refunded GMV
post = o[o.period == "post"]

def table(df, keys):
    g = df.groupby(keys).agg(orders=("order_id", "size"), gmv=("gmv", "sum"), discount=("discount", "sum"), delivery_fee=("delivery_fee", "sum"),
                             net_revenue=("net_revenue", "sum"), rider=("rider_cost", "sum"), packaging=("packaging_cost", "sum"),
                             refunds=("refund_amt", "sum"), refund_loss=("refund_margin_loss", "sum"), on_time=("on_time", "mean")).reset_index()
    return g
ue = table(post, ["city", "hour_band"])
ue["store_cost"] = np.where(ue.hour_band == "00-04 Night", ue.city.map(ns_city) * NIGHTS * STORE_NIGHT, 0.0)
ue["cm_total"] = ue.net_revenue - ue.rider - ue.packaging - ue.store_cost
ue["cm_per_order"] = ue.cm_total / ue.orders
ue["cm_per_order_refund_adj"] = (ue.cm_total - ue.refund_loss) / ue.orders
ue["aov"] = ue.gmv / ue.orders
ue.round(4).to_csv(ROOT/"outputs/unit_econ_band_city.csv", index=False)
tot = table(post, ["hour_band"]); tot["store_cost"] = np.where(tot.hour_band == "00-04 Night", ns_city.sum()*NIGHTS*STORE_NIGHT, 0.0)
tot["cm_total"] = tot.net_revenue - tot.rider - tot.packaging - tot.store_cost; tot["cm_per_order"] = tot.cm_total/tot.orders
tot["cm_per_order_refund_adj"] = (tot.cm_total - tot.refund_loss)/tot.orders
tot["aov"] = tot.gmv/tot.orders
print(tot[["hour_band","orders","aov","cm_per_order","cm_per_order_refund_adj"]].round(2).to_string(index=False))
tot.round(4).to_csv(ROOT/"outputs/unit_econ_band.csv", index=False)

# night waterfall per order + break-even
n = post[post.is_night]; d = post[~post.is_night]
wf = {}
for nm, df, store in [("night", n, ns_city.sum()*NIGHTS*STORE_NIGHT), ("day", d, 0.0)]:
    k = len(df)
    wf[nm] = dict(orders=k, gmv=df.gmv.mean(), discount=-df.discount.mean(), goods_margin=0.22*(df.gmv-df.discount).mean(), delivery_fee=df.delivery_fee.mean(),
                  net_revenue=df.net_revenue.mean(), rider=-df.rider_cost.mean(), packaging=-df.packaging_cost.mean(), store=-store/k,
                  cm=(df.var_cm.sum()-store)/k, refund_adj_cm=(df.var_cm.sum()-store-df.refund_margin_loss.sum())/k)
var_cm_night = n.var_cm.mean()
be = dict(var_cm_per_night_order=var_cm_night, store_night_cost=STORE_NIGHT, breakeven_orders_per_store_night=STORE_NIGHT/var_cm_night,
          actual_orders_per_store_night=len(n)/(ns_city.sum()*NIGHTS))
bycity = {}
for c_, g in n.groupby("city"):
    k = len(g); sn = ns_city[c_]; vm = g.var_cm.mean()
    cost = sn*NIGHTS*STORE_NIGHT
    # scenario: consolidate to 2 night stores, holding city night demand constant (ASSUMPTION: demand retained)
    cost2 = 2*NIGHTS*STORE_NIGHT
    bycity[c_] = dict(orders=k, stores=int(sn), orders_per_store_night=k/(sn*NIGHTS), var_cm=vm, cm_per_order=(g.var_cm.sum()-cost)/k,
                      cm_total=g.var_cm.sum()-cost, cm_total_2stores=g.var_cm.sum()-cost2, cm_per_order_2stores=(g.var_cm.sum()-cost2)/k,
                      orders_per_store_night_2stores=k/(2*NIGHTS))
night_total = sum(v["cm_total"] for v in bycity.values())
scen = dict(night_cm_total=night_total,
            keep_only_BLR_MUM=bycity["Bengaluru"]["cm_total"]+bycity["Mumbai"]["cm_total"],
            consolidate_to_2_stores_each=sum(v["cm_total_2stores"] for v in bycity.values()),
            consolidate_gur_hyd_to_2_stores_keep_blr_mum=bycity["Bengaluru"]["cm_total"]+bycity["Mumbai"]["cm_total"]+bycity["Gurugram"]["cm_total_2stores"]+bycity["Hyderabad"]["cm_total_2stores"],
            shut_gur_hyd=bycity["Bengaluru"]["cm_total"]+bycity["Mumbai"]["cm_total"])

# ---- weekly series for dashboard / trends
wk = post.groupby(["week_no", "is_night"]).agg(orders=("order_id", "size"), gmv=("gmv", "sum")).reset_index()

# ---- BONUS 1: do night users order more during the day? (DiD, plus causal via experiment)
nc = set(n.customer_id)
cu = pd.read_csv(ROOT/"data/raw/customers.csv")[["customer_id"]]
dpre = o[(o.period=="pre") & ~o.is_night].groupby("customer_id").size(); dpost = post[~post.is_night].groupby("customer_id").size()
cu["night_user"] = cu.customer_id.isin(nc)
cu["pre_wk"] = cu.customer_id.map(dpre).fillna(0)/8; cu["post_wk"] = cu.customer_id.map(dpost).fillna(0)/8
cu["chg"] = cu.post_wk - cu.pre_wk
a, b = cu[cu.night_user].chg, cu[~cu.night_user].chg
did = a.mean() - b.mean(); se = np.sqrt(a.var()/len(a) + b.var()/len(b))
bonus1 = dict(night_users=int(cu.night_user.sum()), pre_day_orders_per_week_night_users=cu[cu.night_user].pre_wk.mean(), post_day_orders_per_week_night_users=cu[cu.night_user].post_wk.mean(),
              pre_other=cu[~cu.night_user].pre_wk.mean(), post_other=cu[~cu.night_user].post_wk.mean(), did=did, did_lo=did-1.96*se, did_hi=did+1.96*se, did_p=2*(1-stats.norm.cdf(abs(did/se))),
              experiment_day_orders_lift=ex["outcomes_all_weeks"]["day_orders_per_assigned_user"],
              verdict="No: night users' daytime ordering is unchanged (DiD ~0), and free delivery at night does not lift daytime orders either. Night demand is incremental volume from the same customers, not a halo.")

# ---- BONUS 2: 4-week night demand forecast (weeks 9-12 after launch = 23 Nov - 20 Dec 2026)
users = pd.read_csv(ROOT/"data/raw/experiment_assignment.csv").merge(pd.read_csv(ROOT/"data/raw/customers.csv")[["customer_id","city"]], on="customer_id")
uc = users.groupby("city").size(); fu = users[users.experiment_group=="free_delivery"].groupby("city").size()
wc = n.groupby(["exp_week", "city"]).size().unstack()
ctrl = n[n.experiment_group=="control"].groupby(["exp_week","city"]).size().unstack()
ctrl_n = users[users.experiment_group=="control"].groupby("city").size()
ctrl_rate = (ctrl.loc[3:8].sum()/ctrl_n/6)          # control orders/user/week, weeks 3-8 (stable)
fit = ex["novelty"]["decay_fit"]; fa, fb_half, fc = fit["a"], fit["half_life_weeks"], fit["asymptote_orders_per_user_week"]
bfit = np.log(2)/fb_half
fc_rows = []
for w in range(9, 13):
    eff = fa*np.exp(-bfit*(w-1)) + fc
    for c_ in uc.index:
        status = ctrl_rate[c_]*uc[c_] + fu[c_]*eff            # 50/50 split continues
        no_free = ctrl_rate[c_]*uc[c_]                         # everyone pays the Rs25 fee
        # prediction band: Poisson noise + residual week-to-week sd (control, wks 3-8) + effect uncertainty
        resid_sd = ctrl[c_].loc[3:8].std(ddof=1)/ctrl_n[c_]*uc[c_]
        sd = np.sqrt(status + resid_sd**2 + (fu[c_]*0.0045)**2)
        fc_rows.append(dict(week=w, city=c_, forecast=status, lo=status-1.96*sd, hi=status+1.96*sd, no_free_delivery=no_free))
fcdf = pd.DataFrame(fc_rows)
fcdf.round(1).to_csv(ROOT/"outputs/night_forecast_weeks9_12.csv", index=False)
fc_total = fcdf.groupby("week")[["forecast","no_free_delivery"]].sum()
hist = wc.sum(axis=1)
print(hist.tolist(), fc_total.round(0).to_dict())
# in-sample sanity: apply same model to week 8 and compare
chk = sum(ctrl_rate[c_]*uc[c_] + fu[c_]*(fa*np.exp(-bfit*7)+fc) for c_ in uc.index)
bonus2 = dict(history_weekly_total=hist.tolist(), forecast_weeks=fc_total.round(0).reset_index().to_dict("records"),
              week8_model_fit=chk, week8_actual=int(hist.loc[8]),
              forecast_total_4wk=float(fc_total.forecast.sum()), forecast_total_4wk_lo=float(fcdf.groupby("week").lo.sum().sum()), forecast_total_4wk_hi=float(fcdf.groupby("week").hi.sum().sum()),
              method="control orders/user/week per city (weeks 3-8, flat; trend p=0.12) x all users + free-delivery users x fitted decaying effect (half-life ~1.9 weeks, asymptote ~0). 95% band = Poisson + weekly residual SD + effect uncertainty.")
json.dump(dict(waterfall=wf, breakeven=be, by_city_night=bycity, scenarios=scen, bonus_day_spillover=bonus1, bonus_forecast=bonus2),
          open(ROOT/"outputs/unit_econ.json", "w"), indent=1, default=float)
print(json.dumps(dict(waterfall=wf, breakeven=be, scen=scen, b1=bonus1, b2={k:v for k,v in bonus2.items() if k!='method'}), indent=1, default=float))

# ---- dashboard base table (order-grain slim)
dash = o[["order_id","customer_id","store_id","city","order_date","week_no","exp_week","hour","hour_band","is_night","period","gmv","discount","refund_amt","net_revenue","rider_cost","packaging_cost","on_time","experiment_group"]].copy()
dash["is_night"] = dash.is_night.astype(bool)
dash.to_parquet(ROOT/"data/clean/dashboard_orders.parquet", index=False)
