# Boss-Aware Build Optimization for Elden Ring

Proxy-model + multi-objective optimisation on public data (see the project proposal). CPU-only: **your RTX 4050 is not used** - nothing here benefits from a GPU.

## Setup (Windows, VS Code)
```powershell
cd elden-ring-boss-build
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
In VS Code: *Ctrl+Shift+P -> Python: Select Interpreter -> .venv*.  (macOS/Linux: `source .venv/bin/activate`.)

## Run order
| Step | Command | Output (in `outputs/`) |
|---|---|---|
| 0 | `python -m src.fetch_data` (or drop Kaggle CSVs into `data/raw/`) | raw files |
| 1 | `python -m src.clean` | `audit_report.json`, `audit_raw.md`, `data/processed/*.csv` |
| 2 | `python -m src.clusters` | `boss_clusters.csv`, silhouettes (RQ1) |
| 3 | `python -m src.difficulty` | proxy, importances, stability (RQ2) |
| 4 | fill `data/validation.csv`, `python -m src.validate` | damage-model error |
| 5 | `python -m src.optimize --boss Margit --level 60` | Pareto front |
| 6 | `python -m src.sensitivity --boss Margit --level 60 --n 25` | stability study (RQ3) |
| 7 | `streamlit run app/streamlit_app.py` | demo |

File names must contain `weapon` or `boss` to be picked up; names containing `erdtree`, `dlc` or `shadow` are flagged as DLC.
**No data? Smoke-test first:** `$env:ER_DATA="data_synth"; python -m src.make_synthetic` then run steps 1-6 (synthetic results are meaningless, it only proves the plumbing).
Unit tests: `pytest`.

## What was and wasn't verified
Tested here on synthetic data: cleaning, clustering, difficulty model, optimizer core, sensitivity, unit tests.
**Not tested here (no network in my sandbox):** the real datasets (column names/format may need a tweak in `src/clean.py` - check `audit_report.json`, which shows which columns were found), the `pymoo` NSGA-II path (code follows the 0.6 API; if it errors, the optimizer falls back to random search only when pymoo is *missing*, so paste me any traceback), SHAP and Streamlit.

## Things you must do yourself
1. **Confirm the Fan-API attack values are +0** (spot-check one weapon on the wiki). If they are already max-level, set `UPGRADE_PER_LEVEL = 0` in `src/config.py`.
2. **Replace placeholder assumptions in `src/config.py`** - every `ASSUMPTION` (infusions, stat curve, HP/equip-load knots, attack-speed factors, stat->damage-type matrix) is hand-set, not game data. The validation step is how you justify or calibrate them (validate at upgrade 0 first).
3. **Scadutree Blessing (RQ4):** copy `data/scadutree_blessing_template.csv` to `data/scadutree_blessing.csv` and fill values from a *current* wiki (post-1.12.2). I did not invent numbers. Record the patch and retrieval date in the report.
4. **Licences:** check Fan API / Kaggle / Fextralife terms before redistributing data.

## Known modelling limitations (state these in the report)
- Damage is AR x a crude attack-speed factor, not true DPS or motion values. Boss defences are missing, so boss-awareness comes from HP, text-mined weak/resist phrases and archetype.
- Infusability is not in the data: the optimizer may suggest infusions on unique weapons (`allow_infusions=False` forces Standard).
- Arcane/Mind are fixed at 10; staffs, seals, shields, bows are excluded (`EXCLUDE_CATEGORIES`). Armor is a flat weight + negation input.
- The difficulty proxy is HP-above-stage-typical; the model deliberately cannot see HP or stage, so low R2 is expected and honest.
- `random-search` fallback is for smoke tests only; report results from the pymoo run.
