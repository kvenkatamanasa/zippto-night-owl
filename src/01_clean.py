"""Zippto Night Owl - step 1: clean raw orders.

Run:  python3 src/01_clean.py  (reads data/raw/*, writes data/clean/* and outputs/cleaning_log.json)

Every decision is logged with rows-affected counts (before -> after).
"""
import json, pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "clean"
OUT.mkdir(parents=True, exist_ok=True)
(ROOT / "outputs").mkdir(exist_ok=True)

LAUNCH = pd.Timestamp("2026-09-28 00:00:00")  # IST
log = {"steps": []}


def step(name, issue, rows_affected, before, after, fix):
    log["steps"].append(dict(step=name, issue=issue, rows_affected=int(rows_affected),
                             rows_before=int(before), rows_after=int(after), fix=fix))


o = pd.read_csv(RAW / "orders.csv", dtype=str)
raw_rows = len(o)
log["raw_rows"] = raw_rows

# ---- 1. timestamps: legacy_pos rows are UTC ("...Z"); app rows are already IST -------------
is_utc = o["created_at"].str.endswith("Z")
assert (is_utc == (o.source_system == "legacy_pos")).all()  # ISO-Z <=> legacy_pos, no exceptions
log["raw_rows_utc"] = int(is_utc.sum())
ts = pd.to_datetime(o["created_at"].str.replace("T", " ").str.replace("Z", "", regex=False))
o["created_ist"] = ts + pd.to_timedelta(np.where(is_utc, 330, 0), unit="m")
o["was_utc"] = is_utc
night_before = (ts.dt.hour < 4)  # what you'd get by reading the stamps naively
night_after = (o["created_ist"].dt.hour < 4)
step("timestamps", "legacy_pos rows carry UTC (ISO 'Z') stamps mixed with IST app stamps",
     is_utc.sum(), raw_rows, raw_rows,
     "Parsed both formats, added +05:30 to UTC rows. Naive reading would mis-bucket "
     f"{int((night_before != night_after).sum()):,} rows between night and day.")

# ---- 2. city spellings ------------------------------------------------------------------
raw_city_values = o["city"].nunique()
cmap = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
o["city_clean"] = o["city"].str.strip().str.lower().map(cmap)
assert o["city_clean"].notna().all()
canon = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
step("city", f"{raw_city_values} distinct spellings for 4 cities (BLR, Bangalore, Bombay, Gurgaon, Hyd, case, trailing spaces)",
     (~o["city"].isin(canon)).sum(), raw_rows, raw_rows,
     "strip + lowercase + alias map -> 4 canonical cities; verified against store/rider city.")
stores = pd.read_csv(RAW / "stores.csv")
o = o.merge(stores.rename(columns={"city": "store_city"}), on="store_id", how="left")
assert (o.city_clean == o.store_city).all()  # cleaned city == store city for every row

# ---- 3. split refund rows out ------------------------------------------------------------
o["is_refund_row"] = o["order_id"].str.endswith("-R")
refund_rows = o[o.is_refund_row].copy()
n_refund_rows = len(refund_rows)

# ---- 4. exact + near duplicates (same order_id) -------------------------------------------
# Duplicates are the same order re-sent by the other system: identical in every business field,
# differing only in city spelling / timestamp format (the UTC copy equals the IST copy once converted).
o["_pri"] = (o.source_system != "app").astype(int)  # keep the app copy (native IST) when both exist
o = o.sort_values(["order_id", "_pri"], kind="stable")
dup_mask = o.duplicated("order_id", keep="first")
dup_order_rows = int((dup_mask & ~o.is_refund_row).sum())
dup_refund_rows = int((dup_mask & o.is_refund_row).sum())
# prove they are true duplicates: same IST time + same money fields
k = o[o.order_id.isin(o.loc[dup_mask, "order_id"])]
chk = k.groupby("order_id").agg(t=("created_ist", "nunique"), g=("gmv", "nunique"), c=("customer_id", "nunique"))
assert (chk.t == 1).all() and (chk.g == 1).all() and (chk.c == 1).all()
exact_dups = int(o.drop(columns=["_pri", "created_ist", "city_clean", "store_city", "was_utc", "is_refund_row"]).duplicated().sum())
before = len(o)
o = o[~dup_mask].copy()
log["duplicates"] = dict(total_removed=dup_order_rows + dup_refund_rows, order_rows=dup_order_rows,
                         refund_rows=dup_refund_rows, byte_identical_rows=exact_dups)
step("duplicates", "same order_id appears 2x (re-sent by legacy_pos/app; copies differ only in city spelling/timestamp format)",
     dup_mask.sum(), before, len(o),
     f"Kept 1 row per order_id (prefer app copy). {dup_order_rows:,} order rows + {dup_refund_rows:,} refund rows removed; "
     f"only {exact_dups:,} were byte-identical, so a naive drop_duplicates() would miss {dup_order_rows+dup_refund_rows-exact_dups:,}.")

# ---- 5. test orders -----------------------------------------------------------------------
test_mask = (o.is_test == "True") | o.customer_id.eq("C_TEST_QA") | o.order_id.str.startswith("T")
assert (test_mask == (o.is_test == "True")).all()
before = len(o)
n_test = int(test_mask.sum())
o = o[~test_mask].copy()
step("test_orders", "QA orders: is_test=True, customer C_TEST_QA, order_id 'T...', GMV = Rs 1",
     n_test, before, len(o), "Dropped (flag, id prefix and test customer all agree).")

# ---- 6. refunds as negative rows ------------------------------------------------------------
refunds = o[o.is_refund_row].copy()
refunds["base_id"] = refunds.order_id.str[:-2]
refunds["refund_amt"] = -refunds.gmv.astype(float)
refunds = refunds[["base_id", "refund_amt"]]
orders = o[~o.is_refund_row].copy()
assert refunds.base_id.isin(orders.order_id).all()
assert refunds.base_id.is_unique
step("refunds", "refunds are separate negative-GMV rows (id suffix '-R', status REFUNDED, +6h timestamp, 20-100% of GMV)",
     len(refunds), len(o), len(orders),
     "Moved to a refunds table keyed on original order_id; refund_amt joined back to the order, so GMV is not netted twice "
     "and the refund inherits the ORIGINAL order's hour/city/night flag.")
orders = orders.merge(refunds, left_on="order_id", right_on="base_id", how="left")
orders["refund_amt"] = orders["refund_amt"].fillna(0.0)

# ---- 7. cancelled ----------------------------------------------------------------------------
before = len(orders)
n_cancel = int((orders.status == "CANCELLED").sum())
orders = orders[orders.status == "DELIVERED"].copy()
step("cancelled", "CANCELLED orders have no delivered_minutes / revenue", n_cancel, before, len(orders),
     "Excluded (questions are on delivered orders). Refunded orders keep status DELIVERED on the base row.")
log["delivered_orders_clean"] = len(orders)

# ---- 8. typed + derived columns -----------------------------------------------------------------
for c in ["gmv", "discount", "delivery_fee", "delivered_minutes"]:
    orders[c] = orders[c].astype(float)
orders["promised_minutes"] = orders.promised_minutes.astype(int)
orders["hour"] = orders.created_ist.dt.hour
orders["is_night"] = orders.hour < 4
orders["period"] = np.where(orders.created_ist >= LAUNCH, "post", "pre")
orders["order_date"] = orders.created_ist.dt.normalize()
orders["week_start"] = (orders.order_date - pd.to_timedelta(orders.order_date.dt.weekday, unit="D"))
# experiment weeks counted from launch (week 1 = 28 Sep, a Monday)
orders["exp_week"] = np.where(orders.period == "post", ((orders.order_date - LAUNCH).dt.days // 7) + 1, 0)
orders["week_no"] = ((orders.order_date - pd.Timestamp("2026-08-03")).dt.days // 7) + 1  # 1..16
orders["on_time"] = orders.delivered_minutes <= orders.promised_minutes
bands = pd.cut(orders.hour, [-1, 3, 7, 11, 15, 19, 23],
               labels=["00-04 Night", "04-08 Early AM", "08-12 Morning", "12-16 Afternoon", "16-20 Evening", "20-24 Late eve"])
orders["hour_band"] = bands.astype(str)

rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
cost = json.load(open(RAW / "cost_sheet.json"))
orders["rider_cost"] = orders.hour.map(rider)
orders["packaging_cost"] = cost["packaging_cost_per_order"]
orders["net_revenue"] = cost["gross_margin_on_goods"] * (orders.gmv - orders.discount) + orders.delivery_fee

ea = pd.read_csv(RAW / "experiment_assignment.csv")
orders = orders.merge(ea[["customer_id", "experiment_group"]], on="customer_id", how="left")
assert orders.experiment_group.notna().all()

keep = ["order_id", "customer_id", "store_id", "rider_id", "city_clean", "created_ist", "was_utc", "order_date", "week_start",
        "week_no", "exp_week", "hour", "hour_band", "is_night", "period", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "on_time", "refund_amt", "rider_cost", "packaging_cost", "net_revenue",
        "experiment_group"]
orders = orders[keep].rename(columns={"city_clean": "city"}).sort_values("created_ist").reset_index(drop=True)
orders.to_parquet(OUT / "orders_clean.parquet", index=False)
orders.to_csv(OUT / "orders_clean.csv", index=False)

last_date = orders.order_date.max()
log["last_order_date_ist"] = str(last_date.date())
log["nights_since_launch"] = int((last_date - LAUNCH.normalize()).days + 1)
log["night_enabled_stores"] = int(stores.night_enabled.sum())
log["launch_ist"] = str(LAUNCH)
log["reconciliation"] = {
    "raw_rows": raw_rows, "minus_duplicate_rows": dup_order_rows + dup_refund_rows, "minus_test_rows": n_test,
    "minus_refund_rows": len(refunds), "minus_cancelled": n_cancel, "equals_clean_delivered": len(orders)}
assert raw_rows - (dup_order_rows + dup_refund_rows) - n_test - len(refunds) - n_cancel == len(orders)
json.dump(log, open(ROOT / "outputs" / "cleaning_log.json", "w"), indent=2)
print(json.dumps(log, indent=2))
