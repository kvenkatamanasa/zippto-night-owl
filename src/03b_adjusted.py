"""Step 3b: covariate-adjusted experiment estimate (sensitivity to small pre-launch imbalances)."""
import pandas as pd, numpy as np, statsmodels.formula.api as smf, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
o = pd.read_parquet(ROOT/"data/clean/orders_clean.parquet")
ea = pd.read_csv(ROOT/"data/raw/experiment_assignment.csv").merge(pd.read_csv(ROOT/"data/raw/customers.csv"), on="customer_id")
pre = o[o.period == "pre"].groupby("customer_id").agg(pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum"))
n = o[(o.period == "post") & o.is_night].groupby("customer_id").size().rename("n")
n8 = o[(o.exp_week == 8) & o.is_night].groupby("customer_id").size().rename("n8")
u = ea.join(pre, on="customer_id").join(n, on="customer_id").join(n8, on="customer_id").fillna({"pre_orders": 0, "pre_gmv": 0, "n": 0, "n8": 0})
u["treat"] = (u.experiment_group == "free_delivery").astype(int); u["active"] = (u.pre_orders > 0).astype(int)
u["tenure"] = (pd.Timestamp("2026-08-03") - pd.to_datetime(u.signup_date)).dt.days
cov = "treat+pre_orders+pre_gmv+active+tenure+C(city)"
base = u[u.treat == 0].n.mean(); res = {}
for k, f in [("unadjusted", "n~treat"), ("adjusted", f"n~{cov}")]:
    m = smf.ols(f, u).fit(cov_type="HC1"); ci = m.conf_int().loc["treat"]; b = m.params["treat"]
    res[k] = dict(diff=b, lo=ci[0], hi=ci[1], lift_pct=100*b/base, lift_lo=100*ci[0]/base, lift_hi=100*ci[1]/base)
m8 = smf.ols(f"n8~{cov}", u).fit(cov_type="HC1"); res["week8_adjusted"] = dict(diff=m8.params["treat"], ci=m8.conf_int().loc["treat"].tolist())
json.dump(res, open(ROOT/"outputs/experiment_adjusted.json", "w"), indent=1, default=float); print(res)
