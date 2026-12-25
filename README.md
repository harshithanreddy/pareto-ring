# Pareto Ring

*Boss-Aware Build Optimization for Elden Ring*

A proxy-model and multi-objective optimization approach to Elden Ring character builds, using only public game data.
It cleans weapon and boss data, validates a transparent damage model against a community calculator, and uses NSGA-II
to return Pareto-optimal builds (estimated damage vs. survivability) for a chosen boss and level. A Streamlit demo
shows the results. CPU only; the game is not needed.

**Live demo:** [add your Streamlit link here after deploying]

> Unofficial fan project, not affiliated with FromSoftware or Bandai Namco. All outputs are **proxy estimates, not
> in-game numbers**. See [Limitations](#limitations) before drawing conclusions.

## Headline results

| Area | Result |
| --- | --- |
| Data | 305 weapons and 74 bosses after cleaning (31 of 104 unique boss rows dropped for unreadable HP; 8 boss entries set by hand from a wiki) |
| Damage model | Held-out error vs. calculator **9.4% -> 5.3% MAPE** after calibrating the scaling-letter multipliers (42 spot-checks, 14 weapons, leave-one-weapon-out; in-sample 4.5%) |
| Upgrade scaling | Standard +25 ~ 2.9x the +0 attack rating (7.2% error, n = 4); somber +10 ~ 3.0x (2.9%, n = 4) |
| Robustness: scaling mapping | Rankings stable (Spearman 0.95 vs. 1.00 control; same top weapon in 100% of runs) while absolute damage varies 7.5% |
| Robustness: attack speed | **Not stable** across classes (Spearman 0.77 at +-25%; 0.14 if speed is ignored), so recommendations are reported per weapon class (within-class Spearman 0.86; class leader unchanged in 84% of classes) |
| Boss effect | Damage-type modifiers from wiki negations change the best weapon in up to 9 of 23 classes (Godskin Apostle); lightning weaknesses change nothing |
| Boss archetypes | k-means k = 7 (silhouette 0.40); HDBSCAN 6 clusters, 1 noise point (silhouette 0.49) |
| Difficulty proxy | Negative result: cross-validated R^2 below zero for all models (-0.47, -0.31, -0.16) |

Example (Margit, level 60, Meteoric Ore Blade): raising vigor from 25 to 52 costs about 7% estimated damage rate
and raises effective HP about 2.1x.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt   # full pipeline; use requirements.txt for the demo only
```
Tested with: [paste the "Versions" line printed by `python -m src.check_repo`]

| Step | Command | Output (in `outputs/`) |
| --- | --- | --- |
| 1. Get data | `python -m src.fetch_data` | `data/raw/fan_api/*.json` |
| 2. Clean + audit | `python -m src.clean` | `audit_report.json`, `data/processed/*.csv` |
| 3. Boss archetypes | `python -m src.clusters` | `boss_clusters.csv` |
| 4. Difficulty proxy | `python -m src.difficulty` | `difficulty_importance.csv` |
| 5. Validate damage model | `python -m src.validate --calibrate` | `validation_errors.csv`, `calibrated_mapping.json` |
| 6. Upgrade multipliers | `python -m src.calibrate_upgrade` | `calibrated_upgrade.json` |
| 7. Optimize | `python -m src.optimize --boss Margit --level 60` | `last_front.csv`, `last_leaderboard.csv`, `last_best_per_class.csv` |
| 8. Sensitivity | `python -m src.sensitivity --boss Margit --level 60 --n 25` | `sensitivity_*.csv` |
| 9. Boss effect | `python -m src.boss_effects --level 60 --real` | `boss_effect_real.csv` |
| 10. Demo | `streamlit run app/streamlit_app.py` | |
| Slide figures | `python -m src.make_figures --title "Margit, level 60"` | `figures/*.png` |
| Tests / repo check | `pytest -q` and `python -m src.check_repo` | `repo_check.txt` |

No data yet? Smoke-test the plumbing with fake data: `$env:ER_DATA="data_synth"; python -m src.make_synthetic`, then run
steps 2-8 (results are meaningless).

## Deploy the demo (Streamlit Community Cloud)

The demo needs only these files at run time: `data/processed/weapons_clean.csv`, `data/processed/bosses_clean.csv`,
`data/somber_weapons.txt`, and optionally `outputs/boss_clusters.csv` (archetype labels). The calibrated values live in
`src/config.py`. Deployment does not read this README.

1. Run `python -m src.check_repo` and `pytest -q`; fix anything flagged.
2. Commit and push to GitHub: `git add .` then check `git ls-files` lists `data/processed/*.csv`, `data/somber_weapons.txt`,
   `outputs/boss_clusters.csv` and `requirements.txt`, and does **not** list `data/raw/`.
3. At <https://share.streamlit.io>, sign in with GitHub and choose **Create app**. Select the repository and branch, set the
   main file path to `app/streamlit_app.py`, and under Advanced settings pick Python 3.12.
4. Deploy. The first build takes a few minutes; an optimization run takes roughly 10-30 seconds on shared CPU, and the app
   sleeps after a period of inactivity.
5. Paste the app URL into the **Live demo** line above.

`data/processed/` contains weapon and boss statistics derived from the Fan API, so the demo needs it in the repository.
Check the licence and terms of the Fan API and the wiki before making the repository public.

## Data, inputs and provenance

Raw source data are **not included**. Check each source's terms before redistributing anything.

| Input | Source | Notes |
| --- | --- | --- |
| Weapons and bosses | Elden Ring Fan API JSON (GitHub: `deliton/eldenring-api`) | Retrieved November 2026 (exact date not recorded). Hobbyist-maintained; scaling given as letter grades, boss defense absent |
| `data/validation.csv` | Community weapon AR calculators at Patch 1.17 (vanilla); rechecks on <https://tarnished.dev/weapon-calculator> | 14 weapons x 3 stat levels at +0. Build with `src.import_validation` |
| `data/validation_upgrade.csv` | Same calculators | 4 standard weapons at +25, 4 somber at +10. Template: `src.calibrate_upgrade --template` |
| `data/boss_negations.csv` -> `data/boss_overrides.csv` | Fextralife wiki "Negations" lists, typed by hand | 8 boss entries. Convert with `src.negations_to_overrides`, then re-run `src.clean`. multiplier = 1 - negation/100; physical uses the wiki's Standard value |
| `data/somber_weapons.txt` | Hand-verified | Weapons upgraded to +10 and not infusable. Partial list |
| `data/scadutree_blessing.csv` | Not filled | Optional (RQ4, not attempted) |

## Where the assumptions live

All hand-set modelling assumptions are in `src/config.py`, marked `ASSUMPTION`: the stat growth curve, stat-to-damage-type
matrix, vigor/equip-load tables, roll factors, attack-speed factors per weapon class, infusion modifiers, and the
weakness multipliers. Calibrated values (`DEFAULT_MAPPING`, `UPGRADE_PER_LEVEL`, `SOMBER_PER_LEVEL`) come from steps 5 and 6.
`src/validate.py` keeps the original uncalibrated mapping (`INITIAL_MAPPING`) so the before/after comparison stays honest.

## Limitations

- **Cross-class weapon order depends on hand-set attack-speed factors**, which have no data behind them. Prefer the "best per weapon class" view and the stat-vs-survivability trade-off for a chosen weapon.
- Damage is attack rating x a speed factor, not true DPS. Boss defenses come only from the 8 hand-entered entries; all other bosses are neutral. Modifiers are applied for the whole fight and ignore slash/strike/pierce differences.
- Survivability (HP / (1 - negation) x roll factor) was not validated. Letters A and S are unvalidated. Validation covered 14 weapons at +0 and 8 at upgraded levels, one patch.
- Infusions are off by default (the data cannot say which weapons are infusable); infusion modifiers are illustrative. Mind and arcane are fixed at 10; staffs, seals, shields and bows are excluded.
- 31 of 104 unique boss rows lacked readable HP and were dropped; the somber list is partial.
- The difficulty proxy could not be predicted from the available features.
- Shadow of the Erdtree Scadutree Blessing (RQ4) was not attempted.

## Repository layout

```
src/        pipeline modules (clean, scaling, optimize, validate, sensitivity, ...)
app/        Streamlit demo
tests/      unit tests (7)
data/       raw/ (not committed), processed/ (committed for the demo), manual inputs listed above
outputs/    generated tables and checks (only boss_clusters.csv is committed)
```

## Reproducibility

Random seeds are fixed (optimizer seed 0; sensitivity uses shared stat samples with a re-seeded control). The `--min-vig`,
`--infusions` and `--no-speed` options of `src.optimize` and `src.sensitivity` change the setting being studied; the
headline numbers above use the defaults (minimum vigor 25, infusions off, speed factors on, armor 15 kg / 0.35 negation).
Record the data retrieval date and calculator patch (1.17) with any shared results.

## Licence

Add a licence of your choice for the code (for example MIT) before publishing. No raw game data is included.