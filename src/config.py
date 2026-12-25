"""All modelling assumptions live here so they are easy to audit and vary.
Anything marked ASSUMPTION is a hand-set proxy, NOT a value from the game files."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / os.environ.get("ER_DATA", "data")          # set ER_DATA=data_synth for smoke tests
RAW, PROC = DATA / "raw", DATA / "processed"
OUT = ROOT / ("outputs" if DATA.name == "data" else f"outputs_{DATA.name}")
for _p in (RAW, PROC, OUT):
    _p.mkdir(parents=True, exist_ok=True)

DMG_TYPES = ["phy", "mag", "fire", "ligh", "holy"]
SCALE_STATS = ["str", "dex", "int", "fai"]                # arcane/mind are held at 10 (see README)
FREE_STATS = ["vig", "end", "str", "dex", "int", "fai"]   # stats the optimizer allocates
STAT_MIN, STAT_MAX = 10, 99                               # Wretch-style start: every stat 10, level 1
LETTERS = ["-", "E", "D", "C", "B", "A", "S"]
L2I = {l: i for i, l in enumerate(LETTERS)}

# ASSUMPTION: letter grade -> numeric scaling multiplier (varied in sensitivity.py)
DEFAULT_MAPPING = {'-': 0.0, 'E': 0.209, 'D': 0.303, 'C': 0.543, 'B': 0.812, 'A': 1.062, 'S': 1.262}
MAP_RANGES = [(0.05, 0.40), (0.20, 0.65), (0.40, 0.90), (0.60, 1.15), (0.80, 1.50), (1.00, 1.80)]  # E..S

# ASSUMPTION: stat -> fraction of full scaling reached (soft-cap shape)
GROWTH_X = [1, 20, 40, 60, 80, 99]
GROWTH_Y = [0.0, 0.45, 0.75, 0.90, 1.0, 1.0]

# ASSUMPTION: which stats feed which damage type  (rows: phy, mag, fire, ligh, holy; cols: str, dex, int, fai)
ELEMENT_MATRIX = [[1, 1, 0, 0],
                  [0, 0, 1, 0],
                  [1, 0, 0, 1],
                  [0, 1, 0, 1],
                  [0, 0, 0, 1]]

# ASSUMPTION: Fan-API attack values are +0; each upgrade level adds this fraction of base.
UPGRADE_LEVEL = 25
UPGRADE_PER_LEVEL = 0.0768

# ASSUMPTION / ILLUSTRATIVE infusions. Replace with wiki values before drawing conclusions.
INFUSIONS = {
    "Standard": dict(phy=1.0, add={}, scl=None),
    "Heavy":    dict(phy=1.0, add={}, scl={"str": "B", "dex": "-", "int": "-", "fai": "-"}),
    "Keen":     dict(phy=1.0, add={}, scl={"str": "-", "dex": "B", "int": "-", "fai": "-"}),
    "Quality":  dict(phy=1.0, add={}, scl={"str": "C", "dex": "C", "int": "-", "fai": "-"}),
    "Fire":     dict(phy=0.7, add={"fire": 0.5}, scl={"str": "D", "dex": "-", "int": "-", "fai": "-"}),
    "Magic":    dict(phy=0.7, add={"mag": 0.5}, scl={"str": "-", "dex": "-", "int": "C", "fai": "-"}),
}

# ASSUMPTION: rough relative attack rate by category (AR is not DPS). Unknown categories -> 1.0
SPEED = {"Dagger": 1.6, "Claw": 1.5, "Fist": 1.5, "Whip": 1.3, "Katana": 1.2, "Straight Sword": 1.1,
         "Thrusting Sword": 1.2, "Curved Sword": 1.2, "Axe": 1.0, "Spear": 1.0, "Hammer": 0.95,
         "Greatsword": 0.8, "Great Spear": 0.8, "Halberd": 0.8, "Reaper": 0.85, "Twinblade": 1.0,
         "Greataxe": 0.75, "Great Hammer": 0.7, "Colossal Sword": 0.65, "Colossal Weapon": 0.6}
SPEED.update({
    "Backhand Blade": 1.2,
    "Beast Claw": 1.4,
    "Thrusting Shield": 1.1,
    "Flail": 0.95,
    "Heavy Thrusting Sword": 0.85,
    "Light Greatsword": 0.95,
    "Great Katana": 0.9,
    "Curved Greatsword": 0.85,
    "Warhammer": 0.8
})
EXCLUDE_CATEGORIES = {"Glintstone Staff", "Sacred Seal", "Small Shield", "Medium Shield", "Greatshield",
                      "Light Bow", "Bow", "Greatbow", "Crossbow", "Ballista", "Torch", "Perfume Bottle",
                      "Throwing Blade", "Hand-to-Hand Arts"}

# ASSUMPTION: vigor -> HP, endurance -> equip load (approximate knots)
VIG_X, VIG_Y = [1, 25, 40, 60, 99], [300, 800, 1450, 1900, 2100]
END_X, END_Y = [1, 8, 25, 60, 99], [40, 45, 72, 121, 160]
ROLL_FACTOR = [(0.30, 1.15), (0.70, 1.00), (1.00, 0.85)]  # (max load ratio, survivability multiplier)
WEAK_MULT, RESIST_MULT = 1.25, 0.75                        # applied when boss text says weak / resistant

# ASSUMPTION: rough progression stage per region keyword (0 early .. 10 late); DLC = 11
REGION_STAGE = {"limgrave": 0, "weeping": 1, "stormveil": 1, "liurnia": 2, "raya lucaria": 2, "caelid": 3,
                "dragonbarrow": 3, "siofra": 3, "ainsel": 3, "altus": 4, "gelmir": 5, "leyndell": 5,
                "mohgwyn": 6, "deeproot": 6, "nokron": 6, "mountaintops": 7, "snowfield": 7,
                "haligtree": 8, "elphael": 8, "farum azula": 8, "ashen": 9}
DLC_STAGE = 11
SOMBER_LEVEL = 10
SOMBER_PER_LEVEL = 0.1963