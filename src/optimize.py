"""Multi-objective build optimizer (NSGA-II via pymoo; numpy random-search fallback).
Genes: [weapon idx, infusion idx, 6 relative stat weights]. Weights are decoded into a stat allocation that
spends exactly (level-1) points over vig/end/str/dex/int/fai (each 10..99), so the level budget always holds.
Hard constraints (pymoo G<=0): stat requirements met, equip load <= 100%, infusion allowed."""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
from src.config import *
from src import scaling as sc


@dataclass
class Boss:
    name: str = "Generic boss"
    hp: float = 0.0
    wk: np.ndarray = field(default_factory=lambda: np.ones(5))
    archetype: str = ""
    description: str = ""


def load_boss(name):
    b = pd.read_csv(PROC / "bosses_clean.csv")
    hit = b[b["name"].str.lower().str.contains(name.lower(), regex=False)]
    if hit.empty:
        raise KeyError(f"No boss matching '{name}'")
    r = hit.iloc[0]
    arche = ""
    cp = OUT / "boss_clusters.csv"
    if cp.exists():
        c = pd.read_csv(cp)
        m = c[c["name"] == r["name"]]
        if len(m): arche = str(m.iloc[0].get("archetype", ""))
    return Boss(r["name"], float(r["hp_max"]), np.array([r[f"wk_{t}"] for t in DMG_TYPES], float),
                arche, str(r["description"]))


def load_weapons(exclude=EXCLUDE_CATEGORIES, categories=None):
    w = pd.read_csv(PROC / "weapons_clean.csv")
    w = w[~w["category"].isin(exclude)]
    if categories: w = w[w["category"].isin(categories)]
    return w.reset_index(drop=True)


def allocate(w, pool, lo=STAT_MIN, hi=STAT_MAX):
    """Spread `pool` points over len(w) stats proportionally to w, each capped at hi-lo."""
    w = np.maximum(np.asarray(w, float), 0); n = len(w); cap = hi - lo
    if w.sum() == 0: w = np.ones(n)
    alloc = np.zeros(n); remaining = float(pool); active = np.ones(n, bool)
    for _ in range(n + 1):
        if remaining <= 1e-9 or not active.any(): break
        ww = w * active
        if ww.sum() == 0: ww = active.astype(float)
        new = np.minimum(alloc + remaining * ww / ww.sum(), cap)
        remaining -= (new - alloc).sum(); alloc = new; active = alloc < cap - 1e-9
    a = np.floor(alloc).astype(int); left = int(round(min(pool, cap * n))) - a.sum()
    for i in np.argsort(-(alloc - a)):
        if left <= 0: break
        if a[i] < cap: a[i] += 1; left -= 1
    while left > 0 and (a < cap).any():
        i = int(np.argmax(np.where(a < cap, w, -1))); a[i] += 1; left -= 1
    return lo + a


@dataclass
class Context:
    table: sc.WeaponTable
    boss: Boss
    level: int
    mapping: dict = None
    armor_weight: float = 15.0
    armor_negation: float = 0.35
    two_hand: bool = False
    use_speed: bool = True
    allow_infusions: bool = True
    min_vig: int = 10
    speed_map: dict = None         # overrides config.SPEED (used by the speed sensitivity study)
    blessing: tuple = (1.0, 0.0)   # (damage multiplier, extra damage negation) - Scadutree, user supplied

    def __post_init__(self):
        self.k = sc.mapping_vec(self.mapping)[self.table.lett]           # (nW, nI, 4)
        sm = self.speed_map if self.speed_map is not None else SPEED
        self.speed = np.array([sm.get(c, 1.0) if self.use_speed else 1.0 for c in self.table.category])
        self.pool = int(min(self.level - 1, (STAT_MAX - STAT_MIN) * len(FREE_STATS)))


def evaluate(ctx, wi, ii, weights):
    return evaluate_stats(ctx, wi, ii, allocate(weights, ctx.pool))


def evaluate_stats(ctx, wi, ii, st):
    """Returns dict with objectives (to maximise) and constraint violations (<=0 is feasible)."""
    vig, end, s, d, i_, f = st
    scale = np.array([s, d, i_, f], float)
    if ctx.two_hand: scale[0] = min(99, np.floor(s * 1.5))
    have = np.append(scale, STAT_MIN)                                   # arcane fixed at 10
    short = float(np.maximum(0, ctx.table.req[wi] - have).sum()) + max(0, ctx.min_vig - vig)
    dmg = sc.estimate_damage(ctx.table.base[wi, ii], ctx.k[wi, ii], scale, ctx.boss.wk) * ctx.blessing[0]
    dps = dmg * ctx.speed[wi]
    ratio = (ctx.table.weight[wi] + ctx.armor_weight) / sc.max_equip_load(end)
    ehp = sc.survivability(vig, ratio, ctx.armor_negation, ctx.blessing[1])
    bad_inf = 0.0 if (ii == 0 or (ctx.allow_infusions and not ctx.table.somber[wi])) else 1.0
    return dict(dmg=dmg, dps=dps, ehp=ehp, short=short, ratio=ratio, bad_inf=bad_inf, stats=st)


def nondominated(F):
    """F: (n,2) objectives to MAXIMISE. Returns boolean mask of Pareto-optimal rows."""
    n = len(F); keep = np.ones(n, bool)
    for i in range(n):
        dom = (F >= F[i]).all(axis=1) & (F > F[i]).any(axis=1)
        if dom.any(): keep[i] = False
    return keep


def _random_front(ctx, n=30000, seed=0):
    rng = np.random.default_rng(seed)
    nW, nI = ctx.table.base.shape[:2]
    genes = np.column_stack([rng.integers(0, nW, n), rng.integers(0, nI, n), rng.integers(0, 101, (n, 6))])
    return genes


def _pymoo_genes(ctx, pop, gens, seed):
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.operators.crossover.sbx import SBX
    from pymoo.operators.mutation.pm import PM
    from pymoo.operators.repair.rounding import RoundingRepair
    from pymoo.optimize import minimize
    nW, nI = ctx.table.base.shape[:2]
    # The weapon gene is a label, not a scale, so crossover rarely jumps to a better weapon and a purely random start can
    # settle on the wrong one. Starting from each weapon's best screened build puts every weapon in the race.
    start = _random_front(ctx, n=pop, seed=seed)
    lb = leaderboard(ctx, seed=seed, top=10**6)
    if len(lb):
        by_name = {n: i for i, n in enumerate(ctx.table.names)}
        seeds = np.column_stack([lb.weapon.map(by_name), lb.infusion.map(ctx.table.inf_names.index), lb[FREE_STATS] - STAT_MIN])
        start = np.vstack([seeds, start[:max(0, pop - len(seeds))]]).astype(int)

    class P(ElementwiseProblem):
        def __init__(self):
            super().__init__(n_var=8, n_obj=2, n_ieq_constr=3,
                             xl=np.array([0, 0] + [0] * 6), xu=np.array([nW - 1, nI - 1] + [100] * 6))

        def _evaluate(self, x, out, *a, **k):
            r = evaluate(ctx, int(x[0]), int(x[1]), x[2:])
            out["F"] = [-r["dps"], -r["ehp"]]
            out["G"] = [r["short"], r["ratio"] - 1.0, r["bad_inf"]]

    algo = NSGA2(pop_size=pop, sampling=start,
                 crossover=SBX(prob=0.9, eta=15, vtype=float, repair=RoundingRepair()),
                 mutation=PM(eta=20, vtype=float, repair=RoundingRepair()), eliminate_duplicates=True)
    res = minimize(P(), algo, ("n_gen", gens), seed=seed, verbose=False)
    return None if res.X is None else np.atleast_2d(res.X).astype(int)


def run_optimization(ctx, pop=100, gens=150, seed=0, engine="auto"):
    """Returns (DataFrame of Pareto-optimal builds, engine_used)."""
    genes, used = None, engine
    if engine in ("auto", "pymoo"):
        try:
            genes = _pymoo_genes(ctx, pop, gens, seed); used = "pymoo-nsga2"
        except ImportError:
            if engine == "pymoo": raise
    if genes is None and used != "pymoo-nsga2":
        genes = _random_front(ctx, seed=seed); used = "random-search (pymoo not installed)"
    if genes is None:
        return pd.DataFrame(), used
    rows = []
    for g in genes:
        r = evaluate(ctx, int(g[0]), int(g[1]), g[2:])
        if r["short"] > 0 or r["ratio"] > 1.0 or r["bad_inf"] > 0: continue
        vig, end, s, d, i_, f = r["stats"]
        rows.append(dict(weapon=ctx.table.names[g[0]], category=ctx.table.category[g[0]],
                         infusion=ctx.table.inf_names[g[1]], upgrade=int(ctx.table.upgrade_of[g[0]]),
                         vig=vig, end=end, str=s, dex=d, int=i_, fai=f, level=int(ctx.pool + 1),
                         est_damage=round(r["dmg"], 1), est_dps=round(r["dps"], 1), ehp=round(r["ehp"], 0),
                         equip_ratio=round(r["ratio"], 3)))
    df = pd.DataFrame(rows).drop_duplicates()
    if df.empty: return df, used
    df = df.drop_duplicates(subset=["weapon", "infusion", "est_dps", "ehp"]).reset_index(drop=True)
    keep = nondominated(df[["est_dps", "ehp"]].to_numpy())
    return df[keep].sort_values("est_dps", ascending=False).reset_index(drop=True), used


def _row(ctx, wi, ii, r):
    vig, end, s, d, i_, f = r["stats"]
    return dict(weapon=ctx.table.names[wi], category=ctx.table.category[wi], infusion=ctx.table.inf_names[ii],
                upgrade=int(ctx.table.upgrade_of[wi]), vig=vig, end=end, str=s, dex=d, int=i_, fai=f, level=int(ctx.pool + 1),
                est_damage=round(r["dmg"], 1), est_dps=round(r["dps"], 1), ehp=round(r["ehp"], 0),
                equip_ratio=round(r["ratio"], 3))


def leaderboard(ctx, k=20000, seed=0, top=15):
    """Best feasible build per weapon (max est_dps) under the same constraints, from k random sparse allocations.
    Gives weapon variety that a single Pareto front can hide. Heuristic search: treat as a screening tool."""
    rng = np.random.default_rng(seed)
    stats = np.array([allocate(w, ctx.pool) for w in rng.dirichlet(np.full(6, 0.6), size=k) * 100])
    stats = stats[stats[:, 0] >= ctx.min_vig]
    if not len(stats): return pd.DataFrame()
    have = np.column_stack([stats[:, 2:], np.full(len(stats), STAT_MIN)]).astype(float)   # arcane fixed at 10
    if ctx.two_hand: have[:, 0] = np.minimum(99, np.floor(have[:, 0] * 1.5))
    grown, load = sc.growth(have[:, :4]), np.interp(stats[:, 1], END_X, END_Y)
    nW, nI = ctx.table.base.shape[:2]
    best = []
    for wi in range(nW):                       # every allocation is scored at once, so a large k stays quick
        ok = (have >= ctx.table.req[wi]).all(axis=1) & (ctx.table.weight[wi] + ctx.armor_weight <= load)
        if not ok.any(): continue
        fit, pick = stats[ok], None
        for ii in range(nI):
            if ii > 0 and (not ctx.allow_infusions or ctx.table.somber[wi]): break
            dmg = (1 + (ctx.k[wi, ii] * grown[ok]) @ sc.M.T) @ (ctx.table.base[wi, ii] * ctx.boss.wk)
            j = int(dmg.argmax())
            if pick is None or dmg[j] > pick[0]: pick = (dmg[j], ii, fit[j])
        best.append(_row(ctx, wi, pick[1], evaluate_stats(ctx, wi, pick[1], pick[2])))
    df = pd.DataFrame(best)
    return df.sort_values("est_dps", ascending=False).head(top).reset_index(drop=True) if len(df) else df


def by_category(lb, per=1):
    """Best `per` weapons in each weapon class. Inside a class every weapon shares the same assumed attack-speed
    factor, so this ranking depends only on the (validated) damage model, not on the hand-set speed table."""
    return (lb.sort_values("est_dps", ascending=False).groupby("category").head(per)
              .sort_values("est_dps", ascending=False).reset_index(drop=True))


def rank_shift(lb, lb_neutral):
    """Weapon ranks under a boss's damage-type modifiers vs a neutral boss (both: full leaderboards, best first)."""
    now = lb.reset_index(drop=True).assign(rank=lambda d: np.arange(1, len(d) + 1))
    neu = (lb_neutral.reset_index(drop=True).assign(rank_neutral=lambda d: np.arange(1, len(d) + 1))
           [["weapon", "rank_neutral", "est_dps"]].rename(columns={"est_dps": "dps_neutral"}))
    m = now.merge(neu, on="weapon", how="left"); m["rank_change"] = m["rank_neutral"] - m["rank"]
    return m[["rank", "weapon", "category", "est_dps", "dps_neutral", "rank_neutral", "rank_change"]]


def thin(front, n=12):
    if len(front) <= n: return front
    return front.iloc[np.unique(np.linspace(0, len(front) - 1, n).round().astype(int))]


def blessing_from_file(level):
    """Scadutree Blessing lookup from data/scadutree_blessing.csv (you fill it from a current wiki)."""
    p = DATA / "scadutree_blessing.csv"
    if level is None or not p.exists(): return (1.0, 0.0)
    t = pd.read_csv(p).dropna()
    r = t[t["level"] == level]
    if r.empty: return (1.0, 0.0)
    return (float(r.iloc[0]["damage_mult"]), float(r.iloc[0]["damage_negation"]))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--boss", required=True); ap.add_argument("--level", type=int, default=100)
    ap.add_argument("--armor", type=float, default=15.0); ap.add_argument("--two-hand", action="store_true")
    ap.add_argument("--gens", type=int, default=150); ap.add_argument("--min-vig", type=int, default=25)
    ap.add_argument("--infusions", action="store_true", help="allow infusions on every weapon (data cannot tell which are infusable)")
    ap.add_argument("--no-speed", action="store_true", help="rank by raw damage instead of damage x attack-speed factor")
    a = ap.parse_args()
    ctx = Context(sc.WeaponTable(load_weapons()), load_boss(a.boss), a.level, armor_weight=a.armor, two_hand=a.two_hand,
                  allow_infusions=a.infusions, use_speed=not a.no_speed, min_vig=a.min_vig)
    front, eng = run_optimization(ctx, gens=a.gens)
    print(f"Boss: {ctx.boss.name} | HP~{ctx.boss.hp:.0f} | engine: {eng} | infusions={a.infusions} speed_factor={not a.no_speed} min_vig={a.min_vig}")
    if front.empty:
        print("No feasible builds at this level.")
    else:
        print(f"\nPareto front ({len(front)} builds, showing {min(12, len(front))}):"); print(thin(front).to_string(index=False))
        front.to_csv(OUT / "last_front.csv", index=False)
        full = leaderboard(ctx, top=10**6); lb = full.head(15); lb.to_csv(OUT / "last_leaderboard.csv", index=False)
        print("\nBest build per weapon (top 15) - cross-class order depends on the assumed speed factors:"); print(lb.to_string(index=False))
        bc = by_category(full); bc.to_csv(OUT / "last_best_per_class.csv", index=False)
        print("\nBest weapon in each class (within-class order does NOT depend on the speed factors):"); print(bc.to_string(index=False))