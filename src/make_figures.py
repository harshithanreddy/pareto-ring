"""Make the slide figures from your outputs.
    python -m src.make_figures --title "Margit, level 60"
Writes PNGs (white background, readable on a dark slide) to outputs/figures/. Missing inputs are skipped with a message."""
import argparse, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from src.config import DATA, OUT

FIG = OUT / "figures"; FIG.mkdir(parents=True, exist_ok=True)
NAVY, BLUE, PURPLE, GRAY, ORANGE = "#1B1035", "#1E9BFF", "#6B2FA0", "#9AA0A6", "#F28C28"
plt.rcParams.update({"font.size": 13, "axes.edgecolor": NAVY, "axes.labelcolor": NAVY, "text.color": NAVY, "xtick.color": NAVY,
                     "ytick.color": NAVY, "figure.facecolor": "white", "axes.facecolor": "white",
                     "axes.spines.top": False, "axes.spines.right": False})


def save(fig, name):
    fig.savefig(FIG / name, dpi=200, bbox_inches="tight", facecolor="white"); plt.close(fig); print("wrote", FIG / name)


def pipeline():
    steps = ["Public data\n(Fan API)", "Clean &\naudit", "Damage &\nsurvival model", "Validate vs\ncalculator", "NSGA-II\nPareto search", "Interactive\ndemo"]
    fig, ax = plt.subplots(figsize=(12, 2.2)); ax.axis("off"); w, gap = 1.9, 0.35
    for i, t in enumerate(steps):
        x = i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, 0), w, 0.8, boxstyle="round,pad=0.02,rounding_size=0.12", fc=BLUE if i % 2 == 0 else PURPLE, ec=NAVY, lw=1.5))
        ax.text(x + w / 2, 0.4, t, ha="center", va="center", color="white", fontsize=11.5, fontweight="bold")
        if i < len(steps) - 1: ax.annotate("", xy=(x + w + gap, 0.4), xytext=(x + w, 0.4), arrowprops=dict(arrowstyle="-|>", color=NAVY, lw=2))
    ax.set_xlim(-0.1, len(steps) * (w + gap) - gap + 0.1); ax.set_ylim(-0.05, 0.85); save(fig, "1_pipeline.png")


def validation():
    from src.validate import evaluate, INITIAL_MAPPING
    p = DATA / "validation.csv"
    if not p.exists(): print("skip validation figure (no data/validation.csv)"); return
    df = pd.read_csv(p).dropna(subset=["calc_total_ar"]).reset_index(drop=True)
    b, a = evaluate(df, INITIAL_MAPPING), evaluate(df)
    lowo = None; cj = OUT / "calibrated_mapping.json"
    if cj.exists(): lowo = json.loads(cj.read_text()).get("lowo_mape")
    lo = min(b.calc.min(), b.model.min(), a.model.min()) * 0.92; hi = max(b.calc.max(), b.model.max(), a.model.max()) * 1.04
    fig, axs = plt.subplots(1, 2, figsize=(11, 5), sharex=True, sharey=True)
    for ax, R, t, c in ((axs[0], b, "Before: assumed multipliers", ORANGE), (axs[1], a, "After calibration", BLUE)):
        ax.scatter(R.calc, R.model, s=40, color=c, edgecolor=NAVY, linewidth=0.5, zorder=3)
        ax.plot([lo, hi], [lo, hi], color=GRAY, lw=1.5, ls="--", zorder=1); ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
        sub = f"error {R.pct_err.mean():.1%}" + (f" (in-sample) | held-out {lowo:.1%}" if (R is a and lowo) else " (MAPE)")
        ax.set_title(f"{t}\n{sub}", fontsize=13); ax.set_xlabel("Calculator attack rating")
    axs[0].set_ylabel("Model estimate"); fig.tight_layout(); save(fig, "2_validation.png")


def pareto(title):
    p = OUT / "last_front.csv"
    if not p.exists(): print("skip pareto figure (run src.optimize first)"); return
    f = pd.read_csv(p); top = f.weapon.value_counts().index[:6]
    fig, ax = plt.subplots(figsize=(9, 5)); cols = [BLUE, PURPLE, ORANGE, "#2BB673", "#D64550", GRAY]
    for w, c in zip(top, cols):
        s = f[f.weapon == w]; ax.scatter(s.est_dps, s.ehp, s=45, color=c, edgecolor=NAVY, linewidth=0.4, label=w, zorder=3)
    ax.set_xlabel("Estimated damage rate (proxy)"); ax.set_ylabel("Survivability (effective HP proxy)")
    ax.set_title(f"Pareto-optimal builds: {title}", fontsize=14); ax.grid(color="#E6E6EF", zorder=0); ax.legend(frameon=False, fontsize=11)
    fig.tight_layout(); save(fig, "3_pareto.png")


def sensitivity(no_speed_rho):
    bars = []
    for f, label, col in (("sensitivity_control.csv", "Re-sampling only\n(control)", GRAY), ("sensitivity_runs.csv", "Scaling multipliers\nvaried", BLUE),
                          ("sensitivity_speed_runs.csv", "Attack speed\n+-25%", PURPLE)):
        if (OUT / f).exists(): bars.append((label, pd.read_csv(OUT / f).spearman.mean(), col))
        else: print(f"  (no {f})")
    p = OUT / "sensitivity_no_speed.csv"
    if no_speed_rho is None and p.exists(): no_speed_rho = pd.read_csv(p).spearman.mean()
    if no_speed_rho is not None: bars.append(("Attack speed\nignored", no_speed_rho, ORANGE))
    if not bars: print("skip sensitivity figure"); return
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, (l, v, c) in enumerate(bars):
        ax.bar(i, v, color=c, edgecolor=NAVY, width=0.65, zorder=3); ax.text(i, v + 0.02, f"{v:.2f}", ha="center", fontweight="bold")
    ax.set_xticks(range(len(bars))); ax.set_xticklabels([b[0] for b in bars], fontsize=11); ax.set_ylim(0, 1.15)
    ax.set_ylabel("Rank agreement with baseline\n(Spearman, 1 = identical)"); ax.set_title("How much do weapon rankings move?", fontsize=14)
    ax.grid(axis="y", color="#E6E6EF", zorder=0); fig.tight_layout(); save(fig, "4_sensitivity.png")


def boss_effect():
    p = OUT / "boss_effect_real.csv"
    if not p.exists(): print("skip boss-effect figure (run src.boss_effects --real)"); return
    d = pd.read_csv(p); d = d[~d.scenario.str.startswith("neutral")].drop_duplicates("modifiers").sort_values("classes_with_new_leader")
    fig, ax = plt.subplots(figsize=(9, 4.8)); n = int(d.n_classes.iloc[0])
    lab = [f"{s.split(',')[0][:22]}\n({m[:34]})" for s, m in zip(d.scenario, d.modifiers)]
    ax.barh(range(len(d)), d.classes_with_new_leader, color=PURPLE, edgecolor=NAVY, zorder=3)
    for i, v in enumerate(d.classes_with_new_leader): ax.text(v + 0.15, i, str(int(v)), va="center", fontweight="bold")
    ax.set_yticks(range(len(d))); ax.set_yticklabels(lab, fontsize=9); ax.set_xlabel(f"Weapon classes (of {n}) whose best weapon changes")
    ax.set_title("Boss resistances change the best build", fontsize=14); ax.grid(axis="x", color="#E6E6EF", zorder=0); fig.tight_layout(); save(fig, "5_boss_effect.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--title", default="Margit, level 60")
    ap.add_argument("--no-speed-rho", type=float, default=None, help="Spearman with speed ignored (read from outputs/sensitivity_no_speed.csv if not given)")
    a = ap.parse_args()
    pipeline(); validation(); pareto(a.title); sensitivity(a.no_speed_rho); boss_effect()