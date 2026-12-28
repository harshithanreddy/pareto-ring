"""RQ3 (+RQ4): how much do weapon rankings move when the letter->multiplier mapping changes?

Ranking = best feasible est. DPS per weapon from optimize.leaderboard (same stat samples for every mapping, so only
the mapping changes). CONTROL = default mapping re-run with different random stat samples; this measures how much
'instability' is just sampling noise. The mapping effect only counts to the extent it exceeds the control.
  python -m src.sensitivity --boss Margit --level 60 --n 25
"""
import argparse
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from src.config import *
from src import scaling as sc
from src.optimize import Context, load_boss, load_weapons, leaderboard, blessing_from_file


def ranking(ctx, k, seed):
    return leaderboard(ctx, k=k, seed=seed, top=10**6).set_index("weapon")["est_dps"]


def compare(base, other, topk):
    common = base.index.intersection(other.index)
    tb = set(base.sort_values(ascending=False).head(topk).index)
    to = set(other.sort_values(ascending=False).head(topk).index)
    rho = spearmanr(base[common], other[common])[0] if len(common) > 2 else np.nan
    return dict(top_k_persist=len(tb & to) / topk, spearman=rho, same_top1=int(base.idxmax() == other.idxmax()),
                max_dps=float(other.max()))


def topset(rank, k):
    return set(rank.sort_values(ascending=False).head(k).index)


def within_class(base, other, cat):
    """Mean Spearman inside each weapon class (>=4 weapons) and share of classes whose best weapon is unchanged."""
    rhos, same = [], []
    for c in sorted({cat[w] for w in base.index}):
        ws = [w for w in base.index if cat[w] == c and w in other.index]
        if len(ws) >= 4: rhos.append(spearmanr(base[ws], other[ws])[0])
        if ws: same.append(int(base[ws].idxmax() == other[ws].idxmax()))
    return dict(spearman=float(np.nanmean(rhos)) if rhos else np.nan, class_leader_same=float(np.mean(same)))


def summarise(R, label):
    print(f"{label:<22} top-k persist {R.top_k_persist.mean():5.0%} | Spearman {R.spearman.mean():.2f} | "
          f"same #1 {R.same_top1.mean():4.0%} | CV of best DPS {R.max_dps.std() / R.max_dps.mean():.1%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boss", required=True); ap.add_argument("--level", type=int, default=100)
    ap.add_argument("--n", type=int, default=25); ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--k", type=int, default=20000, help="random stat allocations per weapon")
    ap.add_argument("--armor", type=float, default=15.0); ap.add_argument("--min-vig", type=int, default=25)
    ap.add_argument("--speed-jitter", type=float, default=0.25, help="+/- fraction applied to every attack-speed factor")
    ap.add_argument("--infusions", action="store_true"); ap.add_argument("--no-speed", action="store_true")
    a = ap.parse_args()
    table = sc.WeaponTable(load_weapons()); boss = load_boss(a.boss); rng = np.random.default_rng(0)
    mk = lambda **kw: Context(table, boss, a.level, armor_weight=a.armor, allow_infusions=a.infusions,
                              use_speed=not a.no_speed, min_vig=a.min_vig, **kw)

    base = ranking(mk(), a.k, seed=0)
    if base.empty: raise SystemExit("No feasible weapons at this level - raise --level.")
    ctrl = pd.DataFrame([compare(base, ranking(mk(), a.k, seed=s), a.top) for s in range(1, 11)])
    runs, tops, mranks = [], [topset(base, a.top)], []
    for i in range(a.n):
        m = sc.sample_mapping(rng); r = ranking(mk(mapping=m), a.k, seed=0); mranks.append(r); tops.append(topset(r, a.top))
        runs.append(dict(run=i, **compare(base, r, a.top), **{f"map_{k}": round(v, 3) for k, v in m.items() if k != "-"}))
    R = pd.DataFrame(runs); R.to_csv(OUT / "sensitivity_runs.csv", index=False); ctrl.to_csv(OUT / "sensitivity_control.csv", index=False)
    print(f"boss: {boss.name} | level {a.level} | {len(base)} feasible weapons | infusions={a.infusions} speed={not a.no_speed} min_vig={a.min_vig}")
    summarise(ctrl, "CONTROL (reseeded)"); summarise(R, "MAPPING varied")
    if not a.no_speed:      # speed-factor study: the attack-speed table is hand-set, so test how much rankings depend on it
        cats = sorted(set(table.category)); sruns = []
        for i in range(a.n):
            sm = {c: SPEED.get(c, 1.0) * rng.uniform(1 - a.speed_jitter, 1 + a.speed_jitter) for c in cats}
            r = ranking(mk(speed_map=sm), a.k, seed=0); tops.append(topset(r, a.top)); sruns.append(compare(base, r, a.top))
        S = pd.DataFrame(sruns); S.to_csv(OUT / "sensitivity_speed_runs.csv", index=False)
        summarise(S, f"SPEED +/-{a.speed_jitter:.0%} per class")
        ns = ranking(Context(table, boss, a.level, armor_weight=a.armor, allow_infusions=a.infusions, use_speed=False, min_vig=a.min_vig), a.k, seed=0)
        N = pd.DataFrame([compare(base, ns, a.top)]); N.to_csv(OUT / "sensitivity_no_speed.csv", index=False)
        summarise(N, "NO speed factor at all")
    cat = dict(zip(table.names, table.category)); W = pd.DataFrame([within_class(base, r, cat) for r in mranks])
    print(f"{'WITHIN-CLASS (mapping)':<22} Spearman {W.spearman.mean():.2f} | best weapon of each class unchanged in {W.class_leader_same.mean():.0%} of classes")
    print("WITHIN-CLASS under speed changes: unchanged by construction (all weapons in a class share one speed factor).")
    freq = pd.Series([w for t in tops for w in t]).value_counts() / len(tops)
    robust = freq[freq >= 0.9].index.tolist()
    freq.rename("share_of_runs_in_top_k").to_csv(OUT / "sensitivity_top_weapon_frequency.csv")
    print(f"\nWeapons in the top {a.top} in >=90% of ALL runs (mapping + speed): {', '.join(robust) if robust else 'none'}")
    print("\nRQ3 reading: the hypothesis ('rankings stable, absolute damage not') needs persistence/Spearman to stay high AND the CV of best DPS to be larger.")
    print("Only the gap between the two rows is attributable to the mapping assumption.")

    bp = DATA / "scadutree_blessing.csv"          # RQ4 (stretch): only if you filled the file
    if bp.exists():
        t = pd.read_csv(bp).dropna(); rows = []
        for lv in t["level"]:
            rows.append(dict(blessing=lv, **compare(base, ranking(mk(blessing=blessing_from_file(lv)), a.k, seed=0), a.top)))
        B = pd.DataFrame(rows); B.to_csv(OUT / "blessing_effect.csv", index=False); print("\nRQ4 blessing effect:\n", B.round(3).to_string(index=False))


if __name__ == "__main__":
    main()