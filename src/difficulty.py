"""RQ2: difficulty proxy + interpretable model.  `python -m src.difficulty`

Proxy = how much more HP a boss has than is typical for its progression stage (residual of log10 HP on stage).
CIRCULARITY GUARD: the proxy is a function of HP and stage, so the explanatory model uses NEITHER; it only sees
text-derived flags, DLC, drop count, description length (hp_n_values is excluded too: more HP numbers mechanically inflates hp_max). Expect modest R2 - that is an honest result."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from src.config import *
from src.clusters import text_flags


def main():
    b = pd.read_csv(PROC / "bosses_clean.csv")
    b["description"] = b["description"].fillna("").astype(str)
    y_hp = np.log10(b["hp_max"]); coef = np.polyfit(b["stage"], y_hp, 1)
    b["difficulty_proxy"] = y_hp - np.polyval(coef, b["stage"])
    X = pd.concat([pd.DataFrame([text_flags(d) for d in b["description"]]),
                   pd.DataFrame({"dlc": b["dlc"].astype(int), "n_drops": b["n_drops"],
                                 "desc_len": b["description"].str.len()})], axis=1)
    X = X.fillna(0).loc[:, X.fillna(0).nunique() > 1]
    y = b["difficulty_proxy"].to_numpy()
    if len(b) < 40: print(f"WARNING: only {len(b)} bosses - treat results as exploratory.")
    models = {"gbr": lambda s: GradientBoostingRegressor(random_state=s, n_estimators=150, max_depth=2, learning_rate=0.05),
              "rf": lambda s: RandomForestRegressor(200, min_samples_leaf=3, random_state=s),
              "ridge": lambda s: make_pipeline(StandardScaler(), RidgeCV())}
    imps, rows = {}, []
    for name, mk in models.items():
        for seed in range(3):
            m = mk(seed)
            r2 = cross_val_score(m, X, y, cv=KFold(5, shuffle=True, random_state=seed), scoring="r2").mean()
            m.fit(X, y)
            try:
                import shap
                if name == "gbr":
                    imp = np.abs(shap.TreeExplainer(m).shap_values(X)).mean(0)
                else: raise ImportError
            except Exception:
                imp = permutation_importance(m, X, y, n_repeats=10, random_state=seed).importances_mean
            imps[(name, seed)] = pd.Series(imp, index=X.columns); rows.append((name, seed, r2))
    cv = pd.DataFrame(rows, columns=["model", "seed", "cv_r2"]); I = pd.DataFrame(imps); I.columns = [f"{m}_{sd}" for m, sd in I.columns]
    rho = [spearmanr(I[a], I[c])[0] for i, a in enumerate(I.columns) for c in I.columns[i + 1:]]
    I["mean_importance"] = I.mean(axis=1)
    I.sort_values("mean_importance", ascending=False).to_csv(OUT / "difficulty_importance.csv")
    b[["name", "hp_max", "stage", "difficulty_proxy"]].to_csv(OUT / "difficulty_proxy.csv", index=False)
    print(cv.groupby("model")["cv_r2"].agg(["mean", "std"])); print(f"\nMean Spearman between importance rankings across models/seeds: {np.nanmean(rho):.2f}  (RQ2 stability)")
    print("\nTop drivers:"); print(I["mean_importance"].sort_values(ascending=False).head(8).to_string())


if __name__ == "__main__":
    main()