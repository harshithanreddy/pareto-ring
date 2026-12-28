"""How much do boss damage-type modifiers change the recommendations?
  python -m src.boss_effects --level 60            # hypothetical scenarios (x1.25 weak / x0.75 resistant: ASSUMED values)
  python -m src.boss_effects --level 60 --real     # real bosses that have non-neutral modifiers in your data
Infusions are off by default, as in optimize.py and sensitivity.py. Pass --infusions to allow them.
The "neutral, new samples" row re-runs the neutral boss with other random stat samples: it shows how much is sampling noise.
Writes outputs/boss_effect.csv (or boss_effect_real.csv)"""
import argparse
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from src.config import *
from src import scaling as sc
from src.optimize import Boss, Context, load_weapons, leaderboard, by_category

NAMES = {"phy": "physical", "mag": "magic", "fire": "fire", "ligh": "lightning", "holy": "holy"}


def describe(wk):
    s = ", ".join(f"{t} x{m:g}" for t, m in zip(DMG_TYPES, wk) if abs(m - 1) > 1e-9)
    return s or "neutral"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--level", type=int, default=60); ap.add_argument("--armor", type=float, default=15.0)
    ap.add_argument("--min-vig", type=int, default=25); ap.add_argument("--k", type=int, default=20000, help="random stat allocations; at 300 the best weapon of 4 to 6 classes moves by chance alone"); ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--real", action="store_true", help="use bosses from bosses_clean.csv with non-neutral modifiers")
    ap.add_argument("--infusions", action="store_true", help="allow infusions on every weapon (data cannot tell which are infusable)")
    a = ap.parse_args()
    table = sc.WeaponTable(load_weapons())
    scen = {"neutral": np.ones(5)}
    if a.real:
        b = pd.read_csv(PROC / "bosses_clean.csv"); wc = [f"wk_{t}" for t in DMG_TYPES]
        b = b[(b[wc] != 1.0).any(axis=1)]
        if b.empty: raise SystemExit("No boss has non-neutral modifiers. Add some with: python -m src.negations_to_overrides")
        for _, r in b.iterrows(): scen[r["name"]] = r[wc].to_numpy(float)
    else:
        for t, n in NAMES.items(): scen[f"weak to {n} (x{WEAK_MULT:g})"] = np.where(np.array(DMG_TYPES) == t, WEAK_MULT, 1.0)
        for t, n in NAMES.items(): scen[f"resists {n} (x{RESIST_MULT:g})"] = np.where(np.array(DMG_TYPES) == t, RESIST_MULT, 1.0)
    board = lambda wk, seed=0: leaderboard(Context(table, Boss("", 4000, wk), a.level, armor_weight=a.armor, min_vig=a.min_vig,
                                                   allow_infusions=a.infusions), k=a.k, seed=seed, top=10**6)
    lbs = {name: board(wk) for name, wk in scen.items()}
    scen["neutral, new samples"] = np.ones(5); lbs["neutral, new samples"] = board(np.ones(5), seed=1)
    base = lbs["neutral"].set_index("weapon").est_dps; base_leaders = by_category(lbs["neutral"]).set_index("category").weapon
    rows = []
    for name, lb in lbs.items():
        r = lb.set_index("weapon").est_dps; common = base.index.intersection(r.index)
        lead = by_category(lb).set_index("category").weapon
        rows.append(dict(scenario=name, modifiers=describe(scen[name]), spearman_vs_neutral=spearmanr(base[common], r[common])[0],
                         top_overlap=len(set(base.sort_values(ascending=False).head(a.top).index) & set(r.sort_values(ascending=False).head(a.top).index)) / a.top,
                         classes_with_new_leader=int((lead != base_leaders.reindex(lead.index)).sum()), n_classes=len(lead),
                         top3=", ".join(lb.head(3).weapon)))
    R = pd.DataFrame(rows); R.to_csv(OUT / ("boss_effect_real.csv" if a.real else "boss_effect.csv"), index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 80)
    print(f"Level {a.level}, {len(base)} feasible weapons, infusions={a.infusions}, k={a.k}. Spearman/overlap are vs the neutral boss.\n")
    print(R.round(2).to_string(index=False))
    print("\n" + ("Modifiers come from wiki damage negations (1 - negation/100); physical = wiki 'Standard'." if a.real else
                  "Modifiers are assumed scenario values. Only weapons with elemental damage respond to non-physical modifiers."))


if __name__ == "__main__":
    main()
