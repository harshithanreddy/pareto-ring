"""Exact check on the NSGA-II search.   python -m src.exact_front --boss Margit --level 60
Without infusions, damage is a sum of one term per stat, so the best split of the points left after vigor and endurance can
be found exactly, weapon by weapon. This lists every unbeaten build and compares it with outputs/last_front.csv."""
import argparse
import numpy as np
import pandas as pd
from src.config import *
from src import scaling as sc
from src.optimize import Context, load_boss, load_weapons


def exact_front(ctx):
    """One row per health value that no other build matches with more damage. One-handed, standard infusion only."""
    t, pool, best = ctx.table, ctx.pool, {}
    g = sc.growth(np.arange(STAT_MIN, STAT_MAX + 1)); cap = STAT_MAX - STAT_MIN
    for wi in range(len(t.names)):
        if t.req[wi, 4] > STAT_MIN: continue
        base = t.base[wi, 0] * ctx.boss.wk * ctx.blessing[0]; gain = ctx.k[wi, 0] * (base @ sc.M)
        f = np.full(pool + 1, -np.inf); f[0] = 0.0                      # f[p] = most bonus damage from p points
        for s in range(4):
            new = np.full(pool + 1, -np.inf)
            for x in range(int(max(0, t.req[wi, s] - STAT_MIN)), min(pool, cap) + 1):
                new[x:] = np.maximum(new[x:], f[:pool + 1 - x] + gain[s] * g[x])
            f = new
        for e in range(min(pool, cap) + 1):
            ratio = (t.weight[wi] + ctx.armor_weight) / sc.max_equip_load(STAT_MIN + e)
            if ratio > 1: continue
            for v in range(max(0, ctx.min_vig - STAT_MIN), min(pool - e, cap) + 1):
                if not np.isfinite(f[pool - e - v]): continue
                ehp = round(sc.survivability(STAT_MIN + v, ratio, ctx.armor_negation, ctx.blessing[1]))
                dps = round(float((base.sum() + f[pool - e - v]) * ctx.speed[wi]), 1)
                if dps > best.get(ehp, (0,))[0]: best[ehp] = (dps, t.names[wi], STAT_MIN + v, STAT_MIN + e)
    rows, top = [], 0.0
    for ehp in sorted(best, reverse=True):
        if best[ehp][0] > top:
            top = best[ehp][0]; d, w, v, e = best[ehp]; rows.append(dict(weapon=w, vig=v, end=e, est_dps=d, ehp=ehp))
    return pd.DataFrame(rows[::-1])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--boss", required=True); ap.add_argument("--level", type=int, default=100)
    ap.add_argument("--armor", type=float, default=15.0); ap.add_argument("--min-vig", type=int, default=25); a = ap.parse_args()
    ctx = Context(sc.WeaponTable(load_weapons()), load_boss(a.boss), a.level, armor_weight=a.armor, min_vig=a.min_vig, allow_infusions=False)
    x = exact_front(ctx); x.to_csv(OUT / "exact_front.csv", index=False)
    print(f"{len(x)} unbeaten builds:\n" + x.groupby("weapon", sort=False).agg(builds=("ehp", "size"), dps_max=("est_dps", "max"),
          dps_min=("est_dps", "min"), ehp_min=("ehp", "min"), ehp_max=("ehp", "max")).to_string())
    p = OUT / "last_front.csv"
    if p.exists():
        f = pd.read_csv(p); near = lambda r: ((f.ehp - r.ehp).abs() <= 1) & (f.est_dps >= r.est_dps - 0.15)
        miss = x[[not near(r).any() for r in x.itertuples()]]
        print(f"\nThe last NSGA-II front has {len(f)} builds and finds {len(x) - len(miss)} of these {len(x)}." + ("" if miss.empty else " Missing:\n" + miss.to_string(index=False)))
