"""RQ1: boss archetypes via k-means (silhouette-selected k) and HDBSCAN.  `python -m src.clusters`"""
import re
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, HDBSCAN
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from src.config import *

FLAGS = {"dragon": r"dragon|drake", "demigod": r"demigod|shardbearer|lord", "remembrance": r"remembrance",
         "phases": r"phase|transform|second form", "fire": r"fire|flame|magma", "lightning": r"lightning|thunder",
         "holy": r"holy|golden|erdtree", "magic": r"magic|sorcer|glintstone", "poison_rot": r"poison|rot\b|scarlet",
         "frost": r"frost|ice|snow", "bleed": r"bleed|blood", "mounted": r"mounted|horse|cavalry",
         "duo": r"\b(duo|pair|two|both|twin)\b", "dungeon": r"catacomb|cave|tunnel|dungeon|hero's grave|legacy"}


def text_flags(desc):
    d = str(desc).lower()
    return {f"f_{k}": int(bool(re.search(rx, d))) for k, rx in FLAGS.items()}


def build_features(b):
    X = pd.DataFrame({"log_hp": np.log10(b["hp_max"]), "stage": b["stage"], "dlc": b["dlc"].astype(int),
                      "hp_n_values": b["hp_n_values"]})
    X = pd.concat([X, pd.DataFrame([text_flags(d) for d in b["description"]])], axis=1)
    # wk_* (damage-type modifiers) are deliberately NOT used here: they are neutral for every boss except the few entered
    # by hand, so clustering on them would just recover "which bosses got data entered".
    return X


def main():
    b = pd.read_csv(PROC / "bosses_clean.csv")
    b["description"] = b["description"].fillna("").astype(str)
    X = build_features(b).fillna(0)
    rare = [c for c in X.columns if c.startswith("f_") and X[c].sum() < 4]     # flags seen in <4 bosses only create outliers
    X = X.drop(columns=rare); print(f"dropped rare keyword flags (<4 bosses): {rare}")
    Z = np.clip(StandardScaler().fit_transform(X), -3, 3)                       # cap extreme z-scores
    res = []
    for k in range(2, min(9, len(b))):
        lab = KMeans(k, n_init=10, random_state=0).fit_predict(Z)
        ok_size = np.bincount(lab).min() >= 3          # reject k that creates 1-2 boss "clusters"
        res.append((k, silhouette_score(Z, lab) if ok_size else np.nan))
    sil = pd.DataFrame(res, columns=["k", "silhouette"]); sil.to_csv(OUT / "cluster_silhouette.csv", index=False)
    if sil["silhouette"].notna().any():
        best_k = int(sil.dropna().sort_values("silhouette", ascending=False).iloc[0]["k"])
    else:
        best_k = 2; print("WARNING: every k leaves a cluster with fewer than 3 bosses; falling back to k=2 - check the sizes below")
    km = KMeans(best_k, n_init=10, random_state=0).fit(Z)
    hd = HDBSCAN(min_cluster_size=max(4, len(b) // 25), copy=True).fit_predict(Z)
    zc = pd.DataFrame(km.cluster_centers_, columns=X.columns)
    names = {}
    for c in range(best_k):
        top = zc.loc[c].abs().sort_values(ascending=False).index[:3]
        names[c] = f"A{c}: " + ", ".join(f"{'high' if zc.loc[c, t] > 0 else 'low'} {t}" for t in top)
    out = b[["name", "place", "hp_max", "stage", "dlc"]].copy()
    out["kmeans"] = km.labels_; out["hdbscan"] = hd; out["archetype"] = [names[c] for c in km.labels_]
    out.to_csv(OUT / "boss_clusters.csv", index=False)
    print(sil.to_string(index=False)); print(f"\nchosen k={best_k}; cluster sizes: {np.bincount(km.labels_).tolist()}")
    ok = hd >= 0
    if len(set(hd[ok])) > 1: print(f"HDBSCAN: {len(set(hd[ok]))} clusters, {(~ok).sum()} noise points, silhouette(non-noise)={silhouette_score(Z[ok], hd[ok]):.3f}")
    print("\nArchetypes:"); print(out.groupby("archetype")["name"].apply(lambda s: ", ".join(s.head(6))).to_string())
    print("\nSanity check these against what you know (Margit, Malenia, Radahn...):")


if __name__ == "__main__":
    main()