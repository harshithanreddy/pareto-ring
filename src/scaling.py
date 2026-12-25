"""Transparent proxy model for damage and survivability. Nothing here reproduces game internals."""
import re
import numpy as np
import pandas as pd
from src.config import *

M = np.array(ELEMENT_MATRIX, float)


def mapping_vec(mapping=None):
    mapping = mapping or DEFAULT_MAPPING
    return np.array([mapping[l] for l in LETTERS], float)


def sample_mapping(rng):
    vals = np.maximum.accumulate([rng.uniform(lo, hi) for lo, hi in MAP_RANGES])  # keep E<=D<=...<=S
    return dict(zip(LETTERS, [0.0] + list(vals)))


_warned = set()


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def load_somber(names):
    """Boolean flags for weapons listed in data/somber_weapons.txt (one name per line, '#' comments allowed).
    Somber weapons upgrade to +10 (not +25) and cannot be infused. The game data does not say which are somber."""
    flags = np.zeros(len(names), bool); p = DATA / "somber_weapons.txt"
    if not p.exists(): return flags
    nm = [_norm(n) for n in names]
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        k = _norm(line)
        if not k or line.strip().startswith("#"): continue
        hit = [i for i, n in enumerate(nm) if n == k] or [i for i, n in enumerate(nm) if k in n]
        if len(hit) == 1: flags[hit[0]] = True
        elif k not in _warned: _warned.add(k); print(f"  ! somber_weapons.txt: '{line.strip()}' matched {len(hit)} weapons - ignored")
    return flags


class WeaponTable:
    """Precomputes base damage and scaling-letter indices for every (weapon, infusion) pair."""

    def __init__(self, df, upgrade=None, infusions=INFUSIONS, per_level=None):
        self.df = df.reset_index(drop=True)
        self.names = self.df["name"].to_numpy()
        self.category = self.df["category"].to_numpy()
        self.weight = self.df["weight"].to_numpy(float)
        self.req = self.df[[f"req_{s}" for s in SCALE_STATS + ["arc"]]].to_numpy(float)
        self.inf_names = list(infusions)
        self.somber = load_somber(self.names)
        if upgrade is None:      # normal use: standard weapons at +25, somber ones at +10
            self.upgrade_of = np.where(self.somber, SOMBER_LEVEL, UPGRADE_LEVEL)
            coef = np.where(self.somber, SOMBER_PER_LEVEL, UPGRADE_PER_LEVEL)
        else:                    # validation use: every weapon at a given level
            self.upgrade_of = np.full(len(self.df), int(upgrade))
            c = per_level if per_level is not None else (SOMBER_PER_LEVEL if int(upgrade) == SOMBER_LEVEL else UPGRADE_PER_LEVEL)
            coef = np.full(len(self.df), c)
        self.upgrade = int(self.upgrade_of.max()) if len(self.df) else 0
        nW, nI = len(df), len(infusions)
        base0 = self.df[[f"atk_{t}" for t in DMG_TYPES]].to_numpy(float) * (1 + coef * self.upgrade_of)[:, None]
        lett0 = np.stack([self.df[f"scl_{s}"].map(L2I).fillna(0).astype(int) for s in SCALE_STATS], axis=1)
        self.base = np.zeros((nW, nI, 5)); self.lett = np.zeros((nW, nI, 4), int)
        for j, (nm, inf) in enumerate(infusions.items()):
            b = base0.copy(); phy = base0[:, 0]
            b[:, 0] = phy * inf["phy"]
            for t, fr in inf["add"].items():
                b[:, DMG_TYPES.index(t)] += fr * phy
            self.base[:, j] = b
            self.lett[:, j] = lett0 if inf["scl"] is None else [L2I[inf["scl"][s]] for s in SCALE_STATS]


def growth(stats):
    return np.interp(stats, GROWTH_X, GROWTH_Y)


def estimate_damage(base, k, stats4, boss_mult=None):
    """base: (5,) damage by type; k: (4,) numeric scaling per stat; stats4: (4,) str,dex,int,fai."""
    bonus = M @ (k * growth(stats4))
    per_type = base * (1 + bonus)
    if boss_mult is not None:
        per_type = per_type * boss_mult
    return float(per_type.sum())


def hp_from_vigor(v):   return float(np.interp(v, VIG_X, VIG_Y))
def max_equip_load(e):  return float(np.interp(e, END_X, END_Y))


def roll_factor(ratio):
    for cap, f in ROLL_FACTOR:
        if ratio <= cap:
            return f
    return ROLL_FACTOR[-1][1]


def survivability(vig, load_ratio, armor_negation=0.35, extra_negation=0.0):
    """Effective HP proxy: HP / (1 - negation), scaled by roll category."""
    neg = min(0.9, armor_negation + extra_negation)
    return hp_from_vigor(vig) / (1 - neg) * roll_factor(load_ratio)
