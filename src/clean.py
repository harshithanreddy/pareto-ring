"""Step 1: audit + clean + harmonise weapons and bosses.  `python -m src.clean`
Writes data/processed/{weapons,bosses}_clean.csv and outputs/audit_report.json / audit_raw.md"""
import json, re
import numpy as np
import pandas as pd
from src.config import *
from src.io_utils import load_raw, norm_cols, pick, iter_pairs, parse_list

ATK_KEYS = {"phy": "phy", "mag": "mag", "fir": "fire", "lig": "ligh", "hol": "holy"}


def profile(df, title):
    lines = [f"## {title}", f"rows: {len(df)}", ""]
    for c in df.columns:
        lines.append(f"- `{c}` dtype={df[c].dtype} missing={df[c].isna().mean():.1%}")
    return "\n".join(lines)


def num(x, default=np.nan):
    m = re.search(r"-?\d+(?:\.\d+)?", str(x).replace(",", ""))
    return float(m.group()) if m else default


def clean_weapons(raw, audit):
    df = norm_cols(raw)
    c_name = pick(df, "name", "weaponname"); c_cat = pick(df, "category", "type", "weapontype")
    c_w = pick(df, "weight", "wt"); c_atk = pick(df, "attack", "attackpower", "atk")
    c_sc = pick(df, "scaleswith", "scaling", "scales"); c_rq = pick(df, "requiredattributes", "requirements", "required")
    audit["weapon_columns_found"] = dict(name=c_name, category=c_cat, weight=c_w, attack=c_atk, scaling=c_sc, requirements=c_rq)
    if not c_name or not c_atk:
        raise ValueError(f"Could not find name/attack columns. Columns present: {list(df.columns)}")
    rows = []
    for _, r in df.iterrows():
        row = {"name": str(r[c_name]).strip(), "category": str(r[c_cat]).strip() if c_cat else "Unknown",
               "weight": num(r[c_w]) if c_w else np.nan, "dlc": bool(r["dlc"])}
        for t in DMG_TYPES: row[f"atk_{t}"] = 0.0
        for k, v in iter_pairs(r[c_atk], ("amount",)):
            key = ATK_KEYS.get(k.strip().lower()[:3])
            if key: row[f"atk_{key}"] = num(v, 0.0)
        for s in SCALE_STATS + ["arc"]:
            row[f"scl_{s}"] = "-"; row[f"req_{s}"] = 0.0
        if c_sc:
            for k, v in iter_pairs(r[c_sc], ("scaling",)):
                s = k.strip().lower()[:3]
                letter = str(v).strip().upper()[:1]
                if s in SCALE_STATS + ["arc"]: row[f"scl_{s}"] = letter if letter in L2I else "-"
        if c_rq:
            for k, v in iter_pairs(r[c_rq], ("amount",)):
                s = k.strip().lower()[:3]
                if s in SCALE_STATS + ["arc"]: row[f"req_{s}"] = num(v, 0.0)
        rows.append(row)
    out = pd.DataFrame(rows)
    audit["weapons_raw_rows"] = len(out)
    out = out.rename(columns={}).copy()
    out["dlc"] = df["dlc"].values if "dlc" in df else out["dlc"]
    # drop duplicates by name (keep the most complete)
    out["_filled"] = out.notna().sum(axis=1) + (out[[f"atk_{t}" for t in DMG_TYPES]].sum(axis=1) > 0)
    before = len(out)
    out = out.sort_values("_filled", ascending=False).drop_duplicates("name").drop(columns="_filled")
    audit["weapons_duplicates_dropped"] = before - len(out)
    no_atk = out[[f"atk_{t}" for t in DMG_TYPES]].sum(axis=1) <= 0
    audit["weapons_dropped_no_attack"] = int(no_atk.sum())
    out = out[~no_atk]
    audit["weapons_weight_imputed_median"] = int(out["weight"].isna().sum())
    out["weight"] = out["weight"].fillna(out["weight"].median())
    out["category"] = out["category"].replace({"nan": "Unknown", "": "Unknown"})
    audit["weapons_final"] = len(out)
    return out.sort_values("name").reset_index(drop=True)


WEAK_RE = re.compile(r"(weak|vulnerable|susceptible|sensitive)\w*\s+(?:to\s+)?(.{0,60})", re.I)
RES_RE = re.compile(r"(resistan|immun|strong against)\w*\s*(?:to\s+)?(.{0,60})", re.I)
SYN = {"phy": ["physical", "strike", "slash", "pierce"], "mag": ["magic", "sorcery"], "fire": ["fire", "flame"],
       "ligh": ["lightning"], "holy": ["holy"]}


def weakness_mults(text):
    """Very crude text mining: 'weak to fire' -> fire x1.25 ; 'resistant to holy' -> holy x0.75."""
    m = {t: 1.0 for t in DMG_TYPES}
    text = str(text)
    for rx, mult in ((WEAK_RE, WEAK_MULT), (RES_RE, RESIST_MULT)):
        for hit in rx.finditer(text):
            window = hit.group(2).lower()
            window = re.split(r"[.;]", window)[0]
            for t, words in SYN.items():
                if any(w in window for w in words):
                    m[t] = mult
    return m


def parse_hp(s):
    s = re.sub(r"NG\s*\+?\d*", " ", str(s), flags=re.I)
    vals = [float(v.replace(",", "")) for v in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]
    vals = [v for v in vals if v >= 100]
    return vals


def stage_of(text, dlc):
    if dlc: return float(DLC_STAGE)
    t = str(text).lower()
    hits = [v for k, v in REGION_STAGE.items() if k in t]
    return float(min(hits)) if hits else np.nan


def apply_boss_overrides(out, audit):
    """Optional data/boss_overrides.csv: fix missing HP, add bosses absent from the source, or set damage-type modifiers.
    Columns: name[,hp_max,place,description,dlc,wk_phy,wk_mag,wk_fire,wk_ligh,wk_holy]
    Case-insensitive name match updates an existing row, otherwise adds a new one (needs hp_max).
    wk_* = damage multiplier vs this boss (1.0 neutral, 1.25 = takes 25% more, 0.75 = takes 25% less).
    Take them from a wiki damage-negation table: multiplier = 1 - negation/100."""
    p = DATA / "boss_overrides.csv"
    audit["boss_overrides_applied"] = 0
    if not p.exists(): return out
    ov = pd.read_csv(p).dropna(subset=["name"])
    out = out.copy().reset_index(drop=True)
    wcols = [f"wk_{t}" for t in DMG_TYPES]
    for _, r in ov.iterrows():
        hit = out.index[(out["name"].str.lower() == str(r["name"]).strip().lower()).to_numpy()]
        hp = r.get("hp_max", np.nan)
        if len(hit):
            if pd.notna(hp): out.loc[hit, ["hp_max", "hp_first"]] = float(hp)
        else:
            if pd.isna(hp): print(f"  ! override '{r['name']}' is not in the data and has no hp_max - skipped"); continue
            place = str(r.get("place", "")) if pd.notna(r.get("place", np.nan)) else ""
            desc = str(r.get("description", "")) if pd.notna(r.get("description", np.nan)) else ""
            dlc = bool(r.get("dlc", False)) if pd.notna(r.get("dlc", np.nan)) else False
            row = {"name": str(r["name"]).strip(), "place": place, "description": desc, "dlc": dlc,
                   "hp_max": float(hp), "hp_first": float(hp), "hp_n_values": 1, "n_drops": 0,
                   "stage": stage_of(place, dlc)}
            for t, v in weakness_mults(desc).items(): row[f"wk_{t}"] = v
            out = pd.concat([out, pd.DataFrame([row])], ignore_index=True)
            hit = out.index[[-1]]
        for c in wcols:                                  # explicit modifiers win over text mining
            if c in ov.columns and pd.notna(r[c]): out.loc[hit, c] = float(r[c])
        audit["boss_overrides_applied"] += 1
    out["stage"] = out["stage"].fillna(out["stage"].median())
    return out


def clean_bosses(raw, audit):
    df = norm_cols(raw)
    c_name = pick(df, "name", "bossname"); c_reg = pick(df, "region"); c_loc = pick(df, "location")
    c_desc = pick(df, "description", "desc", "about"); c_hp = pick(df, "healthpoints", "hp", "health")
    c_drop = pick(df, "drops", "drop", "rewards")
    audit["boss_columns_found"] = dict(name=c_name, region=c_reg, location=c_loc, description=c_desc, hp=c_hp, drops=c_drop)
    rows = []
    for _, r in df.iterrows():
        hp = parse_hp(r[c_hp]) if c_hp else []
        place = f"{r[c_reg] if c_reg else ''} {r[c_loc] if c_loc else ''}"
        desc = str(r[c_desc]) if c_desc else ""
        drops = parse_list(r[c_drop]) if c_drop else []
        if c_drop and not drops and isinstance(r[c_drop], str):
            drops = [d for d in r[c_drop].split(",") if d.strip()]
        row = {"name": str(r[c_name]).strip(), "place": place.strip(), "description": desc, "dlc": bool(r["dlc"]),
               "hp_max": max(hp) if hp else np.nan, "hp_first": hp[0] if hp else np.nan, "hp_n_values": len(hp),
               "n_drops": len(drops), "stage": stage_of(place, bool(r["dlc"]))}
        for t, v in weakness_mults(desc).items(): row[f"wk_{t}"] = v
        rows.append(row)
    out = pd.DataFrame(rows)
    audit["bosses_raw_rows"] = len(out)
    before = len(out)
    out = out.sort_values("hp_max").drop_duplicates("name", keep="first")
    audit["bosses_duplicates_dropped"] = before - len(out)
    audit["bosses_hp_unparseable"] = int(out["hp_max"].isna().sum())
    audit["bosses_stage_imputed_median"] = int(out["stage"].isna().sum())
    out["stage"] = out["stage"].fillna(out["stage"].median())
    audit["bosses_with_text_weakness_or_resistance"] = int((out[[f"wk_{t}" for t in DMG_TYPES]] != 1.0).any(axis=1).sum())
    out = apply_boss_overrides(out, audit)
    out = out.dropna(subset=["hp_max"])
    audit["bosses_final"] = len(out)
    return out.sort_values("name").reset_index(drop=True)


def main():
    audit, md = {}, []
    print("Loading weapons..."); rw = load_raw("weapon"); md.append(profile(rw, "Raw weapons"))
    print("Loading bosses...");  rb = load_raw("boss");   md.append(profile(rb, "Raw bosses"))
    w = clean_weapons(rw, audit); b = clean_bosses(rb, audit)
    w.to_csv(PROC / "weapons_clean.csv", index=False); b.to_csv(PROC / "bosses_clean.csv", index=False)
    (OUT / "audit_report.json").write_text(json.dumps(audit, indent=2, default=str))
    (OUT / "audit_raw.md").write_text("\n\n".join(md))
    print(json.dumps(audit, indent=2, default=str))
    print(f"\nWrote {PROC/'weapons_clean.csv'} and {PROC/'bosses_clean.csv'}")


if __name__ == "__main__":
    main()