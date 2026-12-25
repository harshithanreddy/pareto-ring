"""Second validation round: how much does attack grow with upgrade level? (standard +25, somber +10)
    python -m src.calibrate_upgrade --template      # writes data/validation_upgrade.csv; fill calc_total_ar from the calculator
    python -m src.calibrate_upgrade                 # fits UPGRADE_PER_LEVEL and SOMBER_PER_LEVEL
Use the SAME stats as the +0 rows (the template copies them), so the only thing that changes is the upgrade level.
Model: AR(+U) = (1 + p*U) * AR(+0), with AR(+0) from the calibrated letter mapping."""
import argparse, json
import numpy as np
import pandas as pd
from src.config import *
from src import scaling as sc
from src.validate import predict

STANDARD = ["Short Spear", "Parrying Dagger", "Zamor Curved Sword", "Ornamental Straight Sword"]
SOMBER = ["Moonveil", "Dark Moon Greatsword", "Bastard's Stars", "Blade of Calling"]


def template(std, som):
    v = pd.read_csv(DATA / "validation.csv"); rows = []
    for names, up in ((std, UPGRADE_LEVEL), (som, SOMBER_LEVEL)):
        for n in names:
            g = v[v.weapon.map(sc._norm) == sc._norm(n)]
            if len(g) < 2: print(f"  ! {n}: not found in validation.csv"); continue
            r = g.iloc[len(g) // 2]                      # middle stat set
            rows.append(dict(weapon=r.weapon, infusion="Standard", upgrade=up, **{s: int(r[s]) for s in sc.SCALE_STATS},
                             two_hand=int(r.two_hand), calc_total_ar="", calc_plus0=r.calc_total_ar,
                             note=f"set the calculator to +{up}; max upgrade shown should be +{up}"))
    out = DATA / "validation_upgrade.csv"; pd.DataFrame(rows).to_csv(out, index=False)
    print(f"wrote {out}\n" + pd.DataFrame(rows)[["weapon", "upgrade", "str", "dex", "int", "fai", "calc_plus0"]].to_string(index=False))
    print("\nIf the calculator shows a different max upgrade for a weapon (+25 vs +10), swap it for one that matches.")


def fit():
    df = pd.read_csv(DATA / "validation_upgrade.csv").dropna(subset=["calc_total_ar"]).reset_index(drop=True)
    if df.empty: raise SystemExit("Fill calc_total_ar in data/validation_upgrade.csv first.")
    w = pd.read_csv(PROC / "weapons_clean.csv"); t0 = sc.WeaponTable(w, upgrade=0)
    df["m0"] = [predict(t0, r, None) for _, r in df.iterrows()]; df["calc"] = df.calc_total_ar.astype(float)
    df["ratio_calc"] = df.calc / df.calc_plus0 if "calc_plus0" in df else np.nan
    result = {}
    for U, g in df.groupby("upgrade"):
        a = (g.m0 / g.calc).to_numpy(); f = a.sum() / (a ** 2).sum(); p = (f - 1) / U
        cur = SOMBER_PER_LEVEL if U == SOMBER_LEVEL else UPGRADE_PER_LEVEL
        err_new = np.mean(np.abs(g.m0 * f - g.calc) / g.calc)
        err_cur = np.mean(np.abs(g.m0 * (1 + cur * U) - g.calc) / g.calc)
        kind = "somber" if U == SOMBER_LEVEL else "standard"
        result[kind] = dict(upgrade=int(U), per_level=round(float(p), 4), mape_fitted=float(err_new), mape_current=float(err_cur))
        print(f"\n{kind} +{U}:  (n={len(g)})")
        print(g[["weapon", "calc_plus0", "calc", "ratio_calc", "m0"]].round(2).to_string(index=False))
        rc = g.ratio_calc.dropna()
        print(f"  fitted per-level p = {p:.4f}  -> AR(+{U}) = {1 + p * U:.2f} x AR(+0)")
        print(f"  MAPE on these rows: current config ({cur}) {err_cur:.1%}  ->  fitted {err_new:.1%}")
        if len(rc) > 1: print(f"  calculator ratio across weapons: min {rc.min():.2f} max {rc.max():.2f} (spread {(rc.max() - rc.min()) / rc.mean():.0%})")
    (OUT / "calibrated_upgrade.json").write_text(json.dumps(result, indent=2))
    print("\nPaste into src/config.py:")
    if "standard" in result: print(f"UPGRADE_PER_LEVEL = {result['standard']['per_level']}")
    if "somber" in result: print(f"SOMBER_PER_LEVEL = {result['somber']['per_level']}")
    print("\nA wide ratio spread means one multiplier per class is crude (scaling grows differently per weapon): report it as a limitation.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--template", action="store_true")
    ap.add_argument("--standard", default=",".join(STANDARD)); ap.add_argument("--somber", default=",".join(SOMBER)); a = ap.parse_args()
    template(a.standard.split(","), a.somber.split(",")) if a.template else fit()
