"""Step 8: build compact data files for the static (Artifact) dashboard from the cleaned orders."""
import json, pathlib, pandas as pd, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; D = ROOT/"outputs/dashboard"
o = pd.read_parquet(ROOT/"data/clean/dashboard_orders.parquet")
st = pd.read_csv(ROOT/"data/raw/stores.csv"); cities = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
st["city_i"] = st.city.map({c: i for i, c in enumerate(cities)}); sidx = {s: i for i, s in enumerate(st.store_id)}
o["g"] = (o.experiment_group == "free_delivery").astype(int); o["s"] = o.store_id.map(sidx)
o["ontime"] = o.on_time.astype(int)
g = o.groupby(["s", "week_no", "hour", "g"]).agg(n=("order_id", "size"), gmv=("gmv", "sum"), ref=("refund_amt", "sum"), rev=("net_revenue", "sum"),
        rid=("rider_cost", "sum"), pack=("packaging_cost", "sum"), ot=("ontime", "sum")).reset_index()
cols = {c: (g[c].round(2).tolist() if c in ("gmv", "ref", "rev", "rid", "pack") else g[c].astype(int).tolist()) for c in ["s", "week_no", "hour", "g", "n", "gmv", "ref", "rev", "rid", "pack", "ot"]}
users = pd.read_csv(ROOT/"data/raw/experiment_assignment.csv").merge(pd.read_csv(ROOT/"data/raw/customers.csv")[["customer_id", "city"]], on="customer_id")
ucount = [[int(((users.city == c) & (users.experiment_group == gg)).sum()) for gg in ["control", "free_delivery"]] for c in cities]
# night customers: [city_i, group, w9..w16 counts]
n = o[(o.period == "post") & o.is_night]
cc = n.groupby(["customer_id", "city", "g", "week_no"]).size().unstack(fill_value=0).reset_index()
cust = [[cities.index(r.city), int(r.g)] + [int(getattr(r, f"_{i}")) if False else int(r[i]) for i in range(9, 17)] for _, r in cc.assign(**{}).iterrows()] if False else None
wk = cc[[c for c in range(9, 17)]].values.astype(int)
cust = np.column_stack([cc.city.map({c: i for i, c in enumerate(cities)}).values, cc.g.values, wk]).astype(int).tolist()
exp = json.load(open(ROOT/"outputs/experiment.json"))
out = dict(cities=cities, stores=[dict(id=r.store_id, city=int(r.city_i), night=bool(r.night_enabled)) for r in st.itertuples()],
           cols=cols, users=ucount, cust=cust,
           lift=[dict(week=w["week"], lift=w["lift"], lo=w["rel_lo"], hi=w["rel_hi"], free=w["free"], control=w["control"]) for w in exp["weekly"]])
json.dump(out, open(D/"data.json", "w"), separators=(",", ":"))
import os; print(os.path.getsize(D/"data.json")/1e3, "KB", len(g), "rows", len(cust), "night customers")
