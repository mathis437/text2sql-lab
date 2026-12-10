"""Figures and demo data from the committed reports. Run after evaluate-frozen."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from text2sql import benchmark
from text2sql.metrics import wilson

R = Path("reports"); D = Path("docs"); D.mkdir(exist_ok=True)
INK, MUTED, BLUE, ORANGE, GREY = "#1f2328", "#6b7280", "#2563eb", "#d97706", "#9ca3af"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})

runs = {
    "baseline (tuning)": pd.read_csv(R / "tuning_baseline_trivial.csv"),
    "v1 (tuning)": pd.read_csv(R / "tuning_v1.csv"),
    "v2 (tuning)": pd.read_csv(R / "tuning_v2.csv"),
    "baseline (frozen)": pd.read_csv(R / "frozen_baseline_trivial.csv"),
    "v2 (frozen, scored once)": pd.read_csv(R / "frozen_v2.csv"),
}

# Figure 1: accuracy with Wilson intervals
fig, ax = plt.subplots(figsize=(8, 3.6), dpi=160)
names = list(runs)
colors = [GREY, ORANGE, BLUE, GREY, BLUE]
for y, (n, df) in enumerate(runs.items()):
    k, N = int((df.verdict == "correct").sum()), len(df)
    _, lo, hi = wilson(k, N)
    ax.hlines(y, 100 * lo, 100 * hi, color=colors[y], lw=3, alpha=.5)
    ax.plot(100 * k / N, y, "o", color=colors[y], ms=8)
    ax.text(103, y, f"{k}/{N}", va="center", color=INK, fontsize=9)
ax.set_yticks(range(len(names))); ax.set_yticklabels(names); ax.invert_yaxis()
ax.set_xlim(0, 112); ax.set_xlabel("execution accuracy, % (dot = observed, bar = Wilson 95% interval)")
ax.axvline(80, color=MUTED, ls=":", lw=1); ax.text(80.5, -0.55, "pre-registered bar", color=MUTED, fontsize=8)
ax.set_title("Execution accuracy by run", loc="left", color=INK, fontsize=11)
fig.tight_layout(); fig.savefig(D / "fig_accuracy.png"); plt.close(fig)

# Figure 2: errors of v1 on tuning, by family
v1 = runs["v1 (tuning)"]
fam = pd.read_csv(R / "tuning_v1.csv").assign(ok=lambda d: d.verdict == "correct").groupby("family").agg(n=("ok", "size"), k=("ok", "sum")).reset_index()
fam["wrong"] = fam.n - fam.k
fam = fam.sort_values(["wrong", "n"], ascending=[True, False])
fig, ax = plt.subplots(figsize=(8, 4.6), dpi=160)
ax.barh(fam.family, fam.k, color=BLUE, label="correct")
ax.barh(fam.family, fam.wrong, left=fam.k, color=ORANGE, label="wrong")
ax.set_xlabel("tuning questions (prompt v1)"); ax.legend(frameon=False, loc="lower right")
ax.set_title("Where prompt v1 failed on the tuning set", loc="left", fontsize=11, color=INK)
fig.tight_layout(); fig.savefig(D / "fig_v1_errors.png"); plt.close(fig)

# Demo data: every question with its generated SQL and verdict (frozen shown with gold; scored once)
items = {i["id"]: i for i in benchmark.load()}
rows = []
for tag, split, label in [("tuning_v1", "tuning", "v1"), ("tuning_v2", "tuning", "v2"), ("frozen_v2", "frozen", "v2")]:
    df = pd.read_csv(R / f"{tag}.csv")
    for r in df.itertuples():
        it = items[r.id]
        rows.append({"id": r.id, "split": split, "prompt": label, "family": it["family"], "difficulty": it["difficulty"],
                     "question": it["question"], "pred_sql": r.pred_sql, "gold_sql": it["gold_sql"], "verdict": r.verdict})
json.dump(rows, open(D / "demo_data.json", "w"), separators=(",", ":"))
print(len(rows), "demo rows")
