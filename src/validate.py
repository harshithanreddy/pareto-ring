"""Spot-check the proxy damage model against a community calculator.
    python -m src.validate               # error of the current model
    python -m src.validate --calibrate   # exact monotone fit of the letter->multiplier mapping + leave-one-weapon-out check
Tip: validate at upgrade 0 first - it isolates the scaling-letter mapping from the upgrade-curve assumption."""
import argparse, json
import numpy as np
import pandas as pd
from scipy.optimize import nnls
from src.config import *
from src import scaling as sc


# The mapping I originally assumed (never fit to data). Kept here so the before/after comparison stays honest
# even after DEFAULT_MAPPING in config.py has been replaced by a calibrated one.
INITIAL_MAPPING = {"-": 0.0, "E": 0.25, "D": 0.45, "C": 0.65, "B": 0.85, "A": 1.10, "S": 1.30}


def predict(table, row, mapping):
    wi = int(np.where(table.names == row["weapon"])[0][0]); ii = table.inf_names.index(row.get("infusion", "Standard"))
    k = sc.mapping_vec(mapping)[table.lett[wi, ii]]
    s = np.array([row["str"], row["dex"], row["int"], row["fai"]], float)
    if row.get("two_hand", 0): s[0] = min(99, np.floor(s[0] * 1.5))
    return sc.estimate_damage(table.base[wi, ii], k, s)


def _tables(df):
    w = pd.read_csv(PROC / "weapons_clean.csv")
    return {int(u): sc.WeaponTable(w, upgrade=int(u)) for u in df.upgrade.unique()}


def evaluate(df, mapping=None):
    tabs = _tables(df)
    R = df[["weapon", "upgrade"]].copy(); R["calc"] = df.calc_total_ar.to_numpy(float)
    R["model"] = [predict(tabs[int(r.upgrade)], r, mapping) for _, r in df.iterrows()]
    R["abs_err"] = (R.model - R.calc).abs(); R["pct_err"] = R.abs_err / R.calc
    return R


# --- exact calibration -------------------------------------------------------------------------------------
# Damage is linear in the six letter multipliers: pred = c0 + coef @ k. Writing k as cumulative non-negative
# increments keeps E<=D<=...<=S, and the fit becomes non-negative least squares on relative error, with a small
# pull (lam) toward the default increments so letters with little data stay sensible.
def _coefs(df, tabs):
    zero = {l: 0.0 for l in LETTERS}; c0, coef = [], []
    for _, r in df.iterrows():
        t = tabs[int(r["upgrade"])]; b = predict(t, r, zero); c0.append(b)
        coef.append([predict(t, r, {**zero, l: 1.0}) - b for l in LETTERS[1:]])
    return np.array(c0), np.array(coef)


def _fit(c0, coef, calc, lam):
    n = coef.shape[1]; F = np.cumsum(coef[:, ::-1], axis=1)[:, ::-1]
    # Prior target = the ORIGINAL assumed mapping, never config's DEFAULT_MAPPING: once a calibrated mapping is pasted
    # into config, pulling toward it would leak the held-out weapons into leave-one-weapon-out and drift on every rerun.
    dinc = np.diff(np.r_[0, [INITIAL_MAPPING[l] for l in LETTERS[1:]]])
    A = np.vstack([F / calc[:, None], lam * np.eye(n)]); b = np.r_[(calc - c0) / calc, lam * dinc]
    return np.cumsum(nnls(A, b)[0])


def calibrate(df):
    tabs = _tables(df); c0, coef = _coefs(df, tabs); calc = df.calc_total_ar.to_numpy(float); ws = df.weapon.to_numpy()
    dm = np.array([DEFAULT_MAPPING[l] for l in LETTERS[1:]])
    mape = lambda k, m: np.mean(np.abs(c0[m] + coef[m] @ k - calc[m]) / calc[m])
    allrows = np.ones(len(df), bool)
    base = mape(dm, allrows); cv = {}
    init = mape(np.array([INITIAL_MAPPING[l] for l in LETTERS[1:]]), allrows)
    for lam in (0.02, 0.05, 0.1, 0.3, 1.0):
        errs = []
        for w in np.unique(ws):
            te = ws == w; k = _fit(c0[~te], coef[~te], calc[~te], lam)
            errs += list(np.abs(c0[te] + coef[te] @ k - calc[te]) / calc[te])
        cv[lam] = float(np.mean(errs))
    lam = min(cv, key=cv.get); k = _fit(c0, coef, calc, lam)
    seen = [l for l, c in zip(LETTERS[1:], coef.any(axis=0)) if c]
    mapping = {"-": 0.0, **{l: round(float(v), 3) for l, v in zip(LETTERS[1:], k)}}
    print("\n=== Calibration (leave-one-weapon-out) ===")
    print(f"Initial assumed mapping MAPE (never fit):      {init:.1%}   <- the honest 'before'")
    print(f"Current config mapping MAPE (in-sample if you already pasted a calibrated one): {base:.1%}")
    for l, e in cv.items(): print(f"Calibrated, prior strength {l:<4} LOWO MAPE:   {e:.1%}{'   <- chosen' if l == lam else ''}")
    print(f"Final fit on all {len(np.unique(ws))} weapons, in-sample MAPE:  {mape(k, allrows):.1%}   (optimistic; quote the LOWO figure)")
    print(f"Letters present in validation data: {seen}  (others stay near defaults)")
    print("\nPaste into src/config.py if LOWO clearly beats the default mapping:\nDEFAULT_MAPPING =", mapping)
    (OUT / "calibrated_mapping.json").write_text(json.dumps({"mapping": mapping, "prior": lam, "lowo_mape": cv[lam], "initial_mape": init, "current_config_mape": base}, indent=2))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--calibrate", action="store_true"); a = ap.parse_args()
    df = pd.read_csv(DATA / "validation.csv").dropna(subset=["calc_total_ar"]).reset_index(drop=True)
    if df.empty: raise SystemExit("Fill the calc_total_ar column in data/validation.csv first.")
    R = evaluate(df); R.to_csv(OUT / "validation_errors.csv", index=False)
    print(R.round(3).to_string(index=False)); print(f"\nMAE={R.abs_err.mean():.1f}  MAPE={R.pct_err.mean():.1%}  n={len(R)}  over-predicted rows: {(R.model > R.calc).sum()}/{len(R)}")
    if a.calibrate:
        if df.weapon.nunique() < 6: print("Need >= 6 weapons to calibrate."); return
        calibrate(df)


if __name__ == "__main__":
    main()