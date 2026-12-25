"""Creates data/validation.csv with a diverse set of weapons + stat levels; you fill in calc_total_ar from a
community calculator (+0, Standard infusion, one-handed, no buffs, Arcane 10).
  python -m src.make_validation_skeleton            # ~14 weapons x 3 stat levels
  python -m src.make_validation_skeleton --levels 20 50 --per-group 2   # fewer rows to fill"""
import argparse
import numpy as np
import pandas as pd
from src.config import *
from src.optimize import load_weapons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-group", type=int, default=3); ap.add_argument("--extra", type=int, default=2)
    ap.add_argument("--levels", type=int, nargs="+", default=[20, 40, 60]); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", action="store_true"); a = ap.parse_args()
    out = DATA / "validation.csv"
    if out.exists() and not a.force: raise SystemExit(f"{out} exists - use --force to overwrite.")
    w = load_weapons(); rng = np.random.default_rng(a.seed); rank = {l: i for i, l in enumerate(LETTERS)}
    dom = []
    for _, r in w.iterrows():
        sc_ = [rank[r[f"scl_{s}"]] for s in SCALE_STATS]
        dom.append(SCALE_STATS[int(np.argmax(sc_))] if max(sc_) > 0 else "none")
    w["dom"] = dom
    w["elem"] = w[["atk_mag", "atk_fire", "atk_ligh", "atk_holy"]].sum(axis=1) > 0
    picked = []
    for s in SCALE_STATS:
        g = w[w.dom == s]; picked += list(g.sample(min(a.per_group, len(g)), random_state=a.seed).name)
    rest = w[w.elem & ~w.name.isin(picked)]; picked += list(rest.sample(min(a.extra, len(rest)), random_state=a.seed).name)
    rows = []
    for n in picked:
        r = w[w.name == n].iloc[0]
        for L in a.levels:
            st = {s: int(max(r[f"req_{s}"], L if r[f"scl_{s}"] != "-" else STAT_MIN)) for s in SCALE_STATS}
            rows.append(dict(weapon=n, infusion="Standard", upgrade=0, **st, two_hand=0, calc_total_ar="",
                             note=f"{r['category']}; scales {r.dom}; elemental={bool(r.elem)}"))
    df = pd.DataFrame(rows).drop_duplicates(subset=["weapon", "str", "dex", "int", "fai"])
    df.to_csv(out, index=False); print(f"wrote {out} with {len(df)} rows for {len(picked)} weapons"); print(df.to_string(index=False))


if __name__ == "__main__":
    main()
