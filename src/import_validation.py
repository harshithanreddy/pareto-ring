"""Convert your calculator export (columns: set, weapon, str, dex, int, fai, arc, upgrade_level, two_handed, total_ar)
into data/validation.csv. Weapons whose AR *falls* when every stat rises are set aside in outputs/validation_recheck.csv.
    python -m src.import_validation path\\to\\elden_ring_total_ar.csv"""
import re, sys
import pandas as pd
from src.config import DATA, PROC, OUT

STATS = ["str", "dex", "int", "fai"]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def main():
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    src = pd.read_csv(sys.argv[1]); names = {norm(n): n for n in pd.read_csv(PROC / "weapons_clean.csv").name}
    rows, unmatched = [], set()
    for _, r in src.iterrows():
        k = norm(r["weapon"]); hit = names.get(k)
        if hit is None:
            c = [n for kk, n in names.items() if k in kk or kk in k]; hit = c[0] if len(c) == 1 else None
        if hit is None: unmatched.add(r["weapon"]); continue
        rows.append(dict(weapon=hit, infusion="Standard", upgrade=int(r["upgrade_level"]), **{s: int(r[s]) for s in STATS},
                         two_hand=int(bool(r["two_handed"])), calc_total_ar=float(r["total_ar"]), set=int(r["set"]), arc=int(r["arc"])))
    df = pd.DataFrame(rows)
    if unmatched: print("Names not found in weapons_clean.csv (excluded):", sorted(unmatched))
    if (df.arc != 10).any(): print("NOTE: some rows have Arcane != 10; the model ignores arcane, expect extra error there.")
    flagged = []
    for w, g in df.groupby("weapon"):
        g = g.sort_values("set")
        for (_, a), (_, b) in zip(g.iterrows(), g.iloc[1:].iterrows()):
            if all(b[s] >= a[s] for s in STATS) and b.calc_total_ar < a.calc_total_ar: flagged.append(w); break
    bad = df[df.weapon.isin(flagged)]; good = df[~df.weapon.isin(flagged)]
    good.drop(columns=["set", "arc"]).to_csv(DATA / "validation.csv", index=False); bad.to_csv(OUT / "validation_recheck.csv", index=False)
    print(f"validation.csv: {len(good)} rows / {good.weapon.nunique()} weapons")
    print(f"set aside for re-check ({len(flagged)}): {flagged}")
    if len(bad): print(bad[["weapon", "set", *STATS, "calc_total_ar"]].to_string(index=False))


if __name__ == "__main__":
    main()