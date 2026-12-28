# Pareto Ring corrections

Updated with your Blade of Calling reading of 139. These files replace the earlier set.

## How to use these files

1. Copy everything inside `repo/` over your pareto-ring folder and let it replace the old files. The folders match.
2. Run `pytest -q`. You should see 13 passed.
3. Commit and push. The Streamlit demo updates from the repo, and its results will change (see below).

## The three mistakes

1. **The search settled on the wrong weapon.** The 38 builds were led by Meteoric Ore Blade, but Grafted Dragon gives more damage at the same health (868 against 810 at 1,231 health). NSGA-II treats the weapon number like a size, so it got stuck. It now starts from the best build of every weapon. A new exact search (`src/exact_front.py`) confirms the result.
2. **The boss table had infusions switched on.** Every other result, and the report itself, says they are off. It also used 300 random stat splits, too few: the best weapon in 4 to 6 classes changed by luck alone. It now uses 20,000, and luck changes 2 at most.
3. **One calculator reading was mistyped.** Blade of Calling at 20/20/10/20 is 139, not 109. Fixing it lowers the model's error from 5.3% to 4.6% on unseen weapons.

## What to change, and where

| File | Where | What changed |
|---|---|---|
| `src/optimize.py` | `_pymoo_genes`, `leaderboard` | The search starts from each weapon's best build. The per-weapon screen tries 20,000 stat splits, not 300, and no longer infuses somber weapons |
| `src/boss_effects.py` | `main` | Infusions off by default, 20,000 splits, and a "new samples" row that shows the luck |
| `src/config.py` | lines 21, 37 and 82 | The numbers fitted with the corrected reading (E 0.19, D 0.33, C 0.56, B 0.79; upgrades 0.0756 and 0.1931) |
| `data/validation.csv` | line 32 | Blade of Calling at 20/20/10/20 is 139, not 109 |
| `src/sensitivity.py` | `main` | 20,000 splits, and it saves the "speed ignored" result |
| `src/make_figures.py` | `sensitivity`, `boss_effect` | Reads that result instead of a typed-in 0.14 |
| `src/exact_front.py` | new | The exact check |
| `tests/test_model.py` | end of file | Tests for both mistakes |
| `README.md` | headline table, example, setup, deploy steps | New numbers, the real demo link, and no mention of files that aren't in the repo |
| `docs/Summary.pdf` | Key results, Tools | New numbers |
| `docs/full write up.pdf` | 1, 3.5, 3.7, 4.3, 4.4, 4.5, 4.7, 4.8, 7 and 8 | New numbers, and a plain note about the mistakes and the corrected reading |
| `docs/results.pdf` | Headline table, 4, 5, 6 and 7 | New numbers |

The PDFs were rebuilt, so the fonts and page breaks differ a little. Text not listed here is unchanged.

## Old claim, new claim

| Old | New |
|---|---|
| 38 builds, mainly Meteoric Ore Blade, then straight swords | 46 builds: 25 with Grafted Dragon, 19 with Crystal Knife, 2 with Caestus |
| Vigor 25 to 52 on Meteoric Ore Blade: 7% less damage, 2.1 times the health | On Grafted Dragon, vigor 25 to 38 and endurance 10 to 17: 7% less damage, almost 2 times the health |
| 212 weapons usable at level 60 | 233, because more splits are tried |
| Attack speed changed by 25%: agreement 0.77 | 0.76 |
| Attack speed ignored: 0.14 | 0.10 |
| Scaling varied: damage moves 7.5% | 9.1% |
| Inside a class: agreement 0.86, same best weapon in 84% of classes | 0.85 and 74% |
| Godskin Apostle changes 9 of 23 classes | 10 |
| Fire Giant 7 | 9 |
| Godrick 7 | 7 |
| Margit 5 | 5 |
| Godfrey 4 | 6 |
| Mad Pumpkin Head 0, Soldier of Godrick 0 | 2 each |
| Error 9.4% to 5.3% on unseen weapons (4.5% on seen ones) | 8.6% to 4.6% (3.9%) |
| Scaling varied: agreement 0.95 | 0.96 |
| Somber upgrades about 3.0 times, 2.9% error | 2.9 times, 3.1% error |
| Seven unit tests | 13 tests |

The boss groups and the failed difficulty model all checked out and stay as they were.

## Please check these yourself

- **Is Grafted Dragon a somber weapon (+10 max)?** The list in `data/somber_weapons.txt` is partial and it isn't on it, so the model treats it as +25. If it is somber, its damage goes up by about 1.5% and it still leads.
- **"Tested with" in the README.** Run `python -m src.check_repo` on your computer and paste its Versions line.

## Worth knowing

- Grafted Dragon leads because of the assumed speed of fist weapons (1.5, against 1.2 for katanas). On damage per hit, Meteoric Ore Blade is ahead. The write-up says so.
- A much simpler rule, attack times one number per stat level, scores 4.7% on unseen weapons, almost the same as the model's 4.6%. That isn't a mistake, so I left it out of the reports, but be ready for the question.
- If you have slides for this project, `figures/` holds the redrawn charts.
