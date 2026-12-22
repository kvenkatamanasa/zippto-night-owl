"""Step 5: steady-state policy scenarios (8-week equivalent, since-launch basis). Assumption: no free delivery -> everyone behaves like the control arm."""
import json, pathlib, pandas as pd, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]
o = pd.read_parquet(ROOT/"data/clean/orders_clean.parquet"); p = o[(o.period=="post") & o.is_night].copy()
p["v"] = p.net_revenue - p.rider_cost - p.packaging_cost
users = pd.read_csv(ROOT/"data/raw/experiment_assignment.csv").merge(pd.read_csv(ROOT/"data/raw/customers.csv")[["customer_id","city"]], on="customer_id")
stores = pd.read_csv(ROOT/"data/raw/stores.csv"); NIGHTS, SC = 56, 2300.0
res = {}
ctrl = p[p.experiment_group=="control"]
for c, g in ctrl.groupby("city"):
    uc = (users.city==c).sum(); uctrl = ((users.city==c)&(users.experiment_group=="control")).sum()
    orders = len(g) * uc / uctrl               # control demand scaled to all users in city
    vm = g.v.mean(); ns = int(stores[(stores.city==c)&stores.night_enabled].shape[0])
    row = dict(orders_8wk=orders, var_cm_per_order=vm, stores=ns, orders_per_store_night=orders/(ns*NIGHTS),
               cm_total_current_stores=orders*vm - ns*NIGHTS*SC, cm_per_order_current_stores=(orders*vm - ns*NIGHTS*SC)/orders)
    for k in (3, 2):
        row[f"cm_total_{k}_stores"] = orders*vm - k*NIGHTS*SC; row[f"orders_per_store_night_{k}_stores"] = orders/(k*NIGHTS)
    res[c] = row
tot = {k: sum(v[k] for v in res.values()) for k in ["orders_8wk","cm_total_current_stores"]}
free_cost = json.load(open(ROOT/"outputs/experiment.json"))["outcomes_all_weeks"]["night_var_cm_per_assigned_user"]
n_free = int((users.experiment_group=="free_delivery").sum())
res["_summary"] = dict(steady_state_night_cm_all_cities_current_stores=tot["cm_total_current_stores"],
                       free_delivery_cost_8wk_inr=free_cost["diff"]*n_free, free_delivery_cost_ci=[free_cost["lo"]*n_free, free_cost["hi"]*n_free])
json.dump(res, open(ROOT/"outputs/policy_scenarios.json","w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
