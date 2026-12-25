"""Generate fake Fan-API-shaped data into data_synth/ to smoke-test the pipeline before real data.
ER_DATA=data_synth python -m src.make_synthetic   (then run the other steps with ER_DATA=data_synth)"""
import json, os, random
os.environ.setdefault("ER_DATA", "data_synth")
from src.config import RAW

random.seed(1)
cats = ["Dagger", "Straight Sword", "Greatsword", "Colossal Sword", "Katana", "Axe", "Spear", "Hammer", "Glintstone Staff", "Greatshield"]
L = ["-", "E", "D", "C", "B", "A", "S"]
weapons = []
for i in range(160):
    atk = [{"name": "Phy", "amount": random.randint(60, 140)}]
    if random.random() < .3: atk.append({"name": random.choice(["Mag", "Fire", "Ligt", "Holy"]), "amount": random.randint(30, 80)})
    weapons.append({"id": str(i), "name": f"Weapon {i}", "category": random.choice(cats), "weight": round(random.uniform(1.5, 25), 1),
                    "attack": atk, "scalesWith": [{"name": s, "scaling": random.choice(L)} for s in ["Str", "Dex", "Int", "Fai", "Arc"]],
                    "requiredAttributes": [{"name": "Str", "amount": random.randint(5, 40)}, {"name": "Dex", "amount": random.randint(5, 30)},
                                           {"name": "Int", "amount": random.choice([0, 0, 0, 20])}, {"name": "Fai", "amount": 0}, {"name": "Arc", "amount": 0}]})
regions = ["Limgrave", "Weeping Peninsula", "Liurnia of the Lakes", "Caelid", "Altus Plateau", "Leyndell, Royal Capital", "Mountaintops of the Giants", "Crumbling Farum Azula"]
phr = ["Weak to fire.", "Has two phases.", "A dragon.", "Mounted on a horse.", "Casts magic.", "Vulnerable to holy damage.", "Resistant to lightning.", "Causes bleed.", "A demigod."]
def mk(i, dlc, region):
    stage = regions.index(region) if region in regions else 9
    hp = int(random.uniform(500, 1500) * (1 + stage * random.uniform(.5, 1.2)))
    return {"id": str(i), "name": f"{'DLC ' if dlc else ''}Boss {i}", "region": region, "location": "Somewhere", "healthPoints": f"~{hp:,}" + (f" / {hp*2:,}" if random.random() < .3 else ""),
            "description": " ".join(random.sample(phr, 3)), "drops": ["Runes", "Item"]}
bosses = [mk(i, False, random.choice(regions)) for i in range(70)]
dlc = [mk(100 + i, True, "Land of Shadow") for i in range(20)]
(RAW / "synthetic").mkdir(parents=True, exist_ok=True)
json.dump({"data": weapons}, open(RAW / "synthetic" / "weapons.json", "w"))
json.dump({"data": bosses}, open(RAW / "synthetic" / "bosses.json", "w"))
json.dump({"data": dlc}, open(RAW / "synthetic" / "dlc_bosses.json", "w"))
print("wrote synthetic data to", RAW)
