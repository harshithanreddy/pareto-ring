"""Final repository check.   python -m src.check_repo
Verifies that every module is the latest version, config values are calibrated (not placeholders), manual data files
are in place, outputs exist, and records library versions for the README. Writes outputs/repo_check.txt"""
import importlib.metadata as md
import platform
import re
import sys
import pandas as pd
from src.config import ROOT, DATA, RAW, PROC, OUT, EXCLUDE_CATEGORIES, DMG_TYPES
from src import config as C
from src.validate import INITIAL_MAPPING

rows = []
def ok(m): rows.append(("OK  ", m))
def warn(m): rows.append(("WARN", m))
def fail(m): rows.append(("FAIL", m))

SIGNATURES = {   # substrings that only the LATEST version of each file contains
    "src/config.py": ["SOMBER_PER_LEVEL"], "src/io_utils.py": ["docusaurus"],
    "src/clean.py": ["apply_boss_overrides", "explicit modifiers win"], "src/scaling.py": ["load_somber"],
    "src/optimize.py": ["def by_category", "def rank_shift", "speed_map"], "src/clusters.py": ["rare keyword flags"],
    "src/difficulty.py": ["fillna"], "src/sensitivity.py": ["within_class", "speed-jitter"],
    "src/validate.py": ["INITIAL_MAPPING", "def calibrate"], "src/calibrate_upgrade.py": ["SOMBER_LEVEL"],
    "src/import_validation.py": ["validation_recheck"], "src/make_validation_skeleton.py": ["per-group"],
    "src/negations_to_overrides.py": ["skipinitialspace"], "src/boss_effects.py": ["--real"],
    "src/make_synthetic.py": ["synthetic"], "src/fetch_data.py": ["eldenring-api"],
    "app/streamlit_app.py": ["Boss effect", "by_category"], "tests/test_model.py": ["rank_shift"],
    "requirements.txt": ["pymoo"], ".gitignore": ["data/raw"], "README.md": ["Boss-Aware"],
}


def read(rel):
    p = ROOT / rel
    return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else None


def main():
    # 1. files are present and are the latest version -------------------------------------------------------
    for rel, sigs in SIGNATURES.items():
        t = read(rel)
        if t is None: fail(f"missing: {rel}"); continue
        miss = [s for s in sigs if s not in t]
        (warn if miss else ok)(f"{rel}" + (f" looks OUTDATED or wrong (missing {miss})" if miss else ""))
    for stale, why in (("src/boss_effect.py", "duplicate of boss_effects.py - delete it"),
                       ("src/fill_validation.py", "superseded by import_validation.py - safe to delete"),
                       ("calibrate.py", "optional wrapper for validate --calibrate - fine to keep or delete")):
        if (ROOT / stale).exists(): warn(f"{stale}: {why}")
    if "def parse" in (read("src/validate.py") or ""): fail("src/validate.py contains fill_validation code - it was overwritten with the wrong file")

    # 2. config is calibrated, not placeholder --------------------------------------------------------------
    (warn if C.DEFAULT_MAPPING == INITIAL_MAPPING else ok)("DEFAULT_MAPPING " + ("is still the uncalibrated initial mapping" if C.DEFAULT_MAPPING == INITIAL_MAPPING else f"is calibrated: {C.DEFAULT_MAPPING}"))
    for name, placeholder in (("UPGRADE_PER_LEVEL", 0.12), ("SOMBER_PER_LEVEL", 0.30)):
        v = getattr(C, name, None)
        if v is None: fail(f"config.{name} missing")
        else: (warn if abs(v - placeholder) < 1e-9 else ok)(f"{name} = {v}" + (" (still the placeholder)" if abs(v - placeholder) < 1e-9 else ""))

    # 3. data files -------------------------------------------------------------------------------------------
    raws = [p for p in RAW.rglob("*") if p.suffix in (".json", ".csv") and "docusaurus" not in str(p)]
    (ok if raws else fail)(f"data/raw: {len(raws)} data files")
    wp, bp = PROC / "weapons_clean.csv", PROC / "bosses_clean.csv"
    if wp.exists() and bp.exists():
        w, b = pd.read_csv(wp), pd.read_csv(bp); wc = [f"wk_{t}" for t in DMG_TYPES]
        ok(f"processed: {len(w)} weapons, {len(b)} bosses, {int((b[wc] != 1.0).any(axis=1).sum())} bosses with non-neutral modifiers")
        miss = sorted(set(w[~w.category.isin(EXCLUDE_CATEGORIES)].category) - set(C.SPEED))
        (warn if miss else ok)("SPEED " + (f"has no factor for {miss} (default 1.0)" if miss else "covers every weapon category"))
        from src.scaling import load_somber
        n = int(load_somber(w.name.to_numpy()).sum())
        (warn if n < 5 else ok)(f"somber_weapons.txt flags {n} weapons" + ("  (list is short - fine if you only verified a few)" if n < 5 else ""))
    else:
        fail("processed CSVs missing - run python -m src.clean")
    for f, minrows in (("validation.csv", 42), ("validation_upgrade.csv", 8)):
        p = DATA / f
        if p.exists():
            d = pd.read_csv(p); n = int(d.calc_total_ar.notna().sum())
            (ok if n >= minrows else warn)(f"data/{f}: {n} filled rows (expected >= {minrows})")
        else: warn(f"data/{f} missing - validation results cannot be reproduced")
    for f in ("boss_overrides.csv", "boss_negations.csv"):
        (ok if (DATA / f).exists() else warn)(f"data/{f} " + ("present" if (DATA / f).exists() else "missing"))

    # 4. outputs ------------------------------------------------------------------------------------------------
    for f in ("audit_report.json", "boss_clusters.csv", "difficulty_importance.csv", "validation_errors.csv", "calibrated_mapping.json",
              "calibrated_upgrade.json", "sensitivity_runs.csv", "sensitivity_speed_runs.csv", "boss_effect_real.csv", "last_front.csv"):
        (ok if (OUT / f).exists() else warn)(f"outputs/{f} " + ("present" if (OUT / f).exists() else "missing - rerun its step"))

    # 5. git hygiene + versions ----------------------------------------------------------------------------------
    gi = read(".gitignore") or ""
    (ok if "data/raw" in gi else warn)(".gitignore excludes data/raw" if "data/raw" in gi else ".gitignore does NOT exclude data/raw (source data should not be committed)")
    vers = {}
    for pkg in ("pandas", "numpy", "scikit-learn", "scipy", "pymoo", "streamlit", "shap"):
        try: vers[pkg] = md.version(pkg)
        except md.PackageNotFoundError: vers[pkg] = "not installed"
    vline = f"Python {platform.python_version()}; " + "; ".join(f"{k} {v}" for k, v in vers.items())
    counts = {k: sum(1 for s, _ in rows if s.strip() == k) for k in ("OK", "WARN", "FAIL")}
    text = "\n".join(f"[{s}] {m}" for s, m in rows) + f"\n\nVersions for the README: {vline}\n" \
           f"Summary: {counts['OK']} ok, {counts['WARN']} warnings, {counts['FAIL']} failures\n" \
           "Also run:  pytest -q   and   pip freeze > requirements-lock.txt\n"
    print(text); (OUT / "repo_check.txt").write_text(text, encoding="utf-8")
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()