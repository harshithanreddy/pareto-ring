"""Convert wiki damage-negation percentages into boss_overrides.csv modifiers.
Fill data/boss_negations.csv with the numbers exactly as the wiki's 'Negations' list prints them:
    name,hp_max,standard,magic,fire,lightning,holy
    Margit The Fell Omen,4174,0,0,0,0,40
then run:   python -m src.negations_to_overrides
Multiplier = 1 - negation/100 (wiki: 'negation is the % of your damage that gets blocked'; -100 = takes 2x).
Physical uses the wiki's STANDARD value (slash/strike/pierce differences are not modelled).
hp_max is only needed for bosses whose HP is missing from your data. Existing rows in boss_overrides.csv are kept."""
import re
import numpy as np
import pandas as pd
from src.config import DATA, PROC

COLS = {"phy": "standard", "mag": "magic", "fire": "fire", "ligh": "lightning", "holy": "holy"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def main():
    src = pd.read_csv(DATA / "boss_negations.csv", skipinitialspace=True).dropna(subset=["name"])
    missing = [c for c in COLS.values() if c not in src.columns]
    if missing: raise SystemExit(f"boss_negations.csv is missing columns: {missing}")
    if "hp_max" in src.columns:                       # an unquoted comma inside a name shifts every later column
        bad = src[pd.to_numeric(src["hp_max"], errors="coerce").isna() & src["hp_max"].notna()]
        if len(bad):
            raise SystemExit("These rows look broken - names containing a comma must be wrapped in double quotes, "
                             'e.g. "Godfrey, First Elden Lord":\n' + "\n".join(f"  {n}" for n in bad["name"]))
    short = [str(n) for n, row in zip(src["name"], src[list(COLS.values())].isna().any(axis=1)) if row]
    if short: print("  ! blank values (treated as neutral = no modifier) for: " + "; ".join(short))
    known = pd.read_csv(PROC / "bosses_clean.csv").name.tolist() if (PROC / "bosses_clean.csv").exists() else []
    kn = {norm(n): n for n in known}
    rows = []
    for _, r in src.iterrows():
        k = norm(r["name"]); name = kn.get(k)
        if name is None:
            c = [n for kk, n in kn.items() if k in kk or kk in k]; name = c[0] if len(c) == 1 else None
        if name is None:
            name = str(r["name"]).strip()
            has_hp = "hp_max" in src.columns and pd.notna(r.get("hp_max"))
            print(f"  ! '{name}' is not in your boss data - " + ("added as a new boss using the HP in your file" if has_hp else "it needs an hp_max in your file or it will be skipped"))
        row = {"name": name}
        if "hp_max" in src.columns and pd.notna(r.get("hp_max")): row["hp_max"] = float(r["hp_max"])
        for t, c in COLS.items():
            neg = float(r[c]) if pd.notna(r[c]) else 0.0
            row[f"wk_{t}"] = round(float(np.clip(1 - neg / 100, 0.0, 3.0)), 3)
        rows.append(row)
        print(f"{str(r['name'])[:34]:<35}-> {name[:34]:<35}" + "  ".join(f"{t} x{row[f'wk_{t}']:g}" for t in COLS))
    new = pd.DataFrame(rows); p = DATA / "boss_overrides.csv"
    old = pd.read_csv(p) if p.exists() else pd.DataFrame(columns=["name"])
    for c in new.columns:
        if c not in old.columns: old[c] = np.nan
    old["_k"] = old["name"].map(norm)
    for _, r in new.iterrows():
        idx = old.index[old["_k"] == norm(r["name"])]
        if len(idx):
            for c in new.columns:
                if c != "name" and pd.notna(r[c]): old.loc[idx, c] = r[c]
        else:
            old = pd.concat([old, pd.DataFrame([{**r.to_dict(), "_k": norm(r["name"])}])], ignore_index=True)
    old.drop(columns="_k").to_csv(p, index=False)
    print(f"\nupdated {p} ({len(old)} rows). Now run: python -m src.clean")


if __name__ == "__main__":
    main()