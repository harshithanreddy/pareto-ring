"""Merge pasted calculator values into data/validation.csv and sanity-check them.
Each text file has lines like 'moonveil 149'. Give the files in order LOWEST -> HIGHEST stat level
(the same order as --levels used in make_validation_skeleton, default 20 40 60):
    python -m src.fill_validation low.txt mid.txt high.txt
Names are matched loosely ('serpent god' finds "Serpent-God's Curved Sword"). Works for weapons that have one row per level."""
import re, sys
import numpy as np
import pandas as pd
from src.config import DATA


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def parse(path):
    out = {}
    for line in open(path, encoding="utf-8-sig"):
        m = re.match(r"^\s*(.+?)\s*(\d+(?:\.\d+)?)\s*$", line)
        if m: out[norm(m.group(1))] = (m.group(1).strip(), float(m.group(2)))
    return out


def find(key, names):
    exact = [n for n in names if norm(n) == key]
    if exact: return exact[0]
    hits = [n for n in names if key in norm(n)]
    return hits[0] if len(hits) == 1 else (None if not hits else hits)


def main():
    files = sys.argv[1:]
    if not files: raise SystemExit(__doc__)
    p = DATA / "validation.csv"; df = pd.read_csv(p); df["calc_total_ar"] = pd.to_numeric(df["calc_total_ar"], errors="coerce")
    names = list(df.weapon.unique()); filled = {}
    for j, f in enumerate(files):
        for key, (label, val) in parse(f).items():
            w = find(key, names)
            if w is None: print(f"  ! '{label}' ({f}): no weapon matches"); continue
            if isinstance(w, list): print(f"  ! '{label}' ({f}): ambiguous -> {w}"); continue
            idx = df.index[df.weapon == w]
            if len(idx) != len(files): print(f"  ! {w}: has {len(idx)} rows but {len(files)} lists - fill this one by hand"); continue
            df.loc[idx[j], "calc_total_ar"] = val; filled.setdefault(w, {})[j] = val
    print("\nSanity check (AR must not fall as stats rise):")
    bad = 0
    for w, d in filled.items():
        v = [d.get(j) for j in range(len(files))]; seen = [x for x in v if x is not None]
        if any(b < a for a, b in zip(seen, seen[1:])): bad += 1; print(f"  CHECK {w}: {v}")
    if not bad: print("  all monotone")
    df.to_csv(p, index=False)
    print(f"\n{df.calc_total_ar.notna().sum()} of {len(df)} rows filled -> {p}")
    missing = df[df.calc_total_ar.isna()].weapon.unique()
    if len(missing): print("Still empty:", ", ".join(missing))


if __name__ == "__main__":
    main()