import json, pathlib, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
ROOT = pathlib.Path(__file__).resolve().parents[1]
ue = json.load(open(ROOT/"outputs/unit_econ.json")); ps = json.load(open(ROOT/"outputs/policy_scenarios.json"))
BLUE, ORANGE, INK, GREY = "#257de0", "#f47230", "#191919", "#9c9c9c"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY, "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": .6})
# 1. night vs day waterfall
fig, axs = plt.subplots(1, 2, figsize=(10.5, 3.9), sharey=True)
for ax, side in zip(axs, ["night", "day"]):
    w = ue["waterfall"][side]
    steps = [("Goods\nmargin", w["goods_margin"]), ("Delivery\nfee", w["delivery_fee"]), ("Rider", w["rider"]), ("Packaging", w["packaging"]), ("Night\nstore", w["store"])]
    cum = 0
    for i, (lab, v) in enumerate(steps):
        ax.bar(i, v, bottom=cum, color=BLUE if v >= 0 else ORANGE, width=.62); 
        if abs(v) > 0.5: ax.text(i, cum + v + (3 if v >= 0 else -3), f"{v:+.0f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=9, color=INK); cum += v
    ax.bar(len(steps), cum, color="#555", width=.62); ax.text(len(steps), cum + (3 if cum >= 0 else -3), f"{cum:+.1f}", ha="center", va="bottom" if cum >= 0 else "top", fontsize=9, fontweight="bold")
    ax.set_xticks(range(len(steps) + 1)); ax.set_xticklabels([s[0] for s in steps] + ["Contribution\nmargin"], fontsize=8.5)
    ax.axhline(0, color=INK, lw=.8); ax.set_title(f"{side.title()} order: ₹ per order since launch", loc="left", fontsize=11)
axs[0].set_ylim(-90, 160)
plt.tight_layout(); plt.savefig(ROOT/"outputs/figs/waterfall.png", dpi=180); plt.close()
# 2. orders per store-night vs break-even, by city
cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
cur = [ue["by_city_night"][c]["orders_per_store_night"] for c in cities]; be = [2300/ue["by_city_night"][c]["var_cm"] for c in cities]
fig, ax = plt.subplots(figsize=(7.5, 3.6)); x = np.arange(4)
ax.bar(x, cur, .5, color=ORANGE, label="Actual night orders per store-night"); ax.scatter(x, be, color=INK, zorder=5, s=900, marker="_", linewidths=3, label="Break-even (₹2,300 ÷ variable margin)")
for i, (a, b) in enumerate(zip(cur, be)): ax.text(i, a / 2, f"{a:.0f}", ha="center", color="white", fontsize=11, fontweight="bold"); ax.text(i + .3, b, f"{b:.0f}", va="center", fontsize=9)
ax.set_xticks(x); ax.set_xticklabels(cities); ax.legend(frameon=False, fontsize=8.5, loc="upper right"); ax.set_ylim(0, 62)
ax.set_title("Only Bengaluru is near the break-even volume", loc="left", fontsize=11)
plt.tight_layout(); plt.savefig(ROOT/"outputs/figs/breakeven.png", dpi=180); plt.close()
