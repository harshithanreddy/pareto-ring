import ast, glob, json, re
from pathlib import Path
import numpy as np
import pandas as pd
from src.config import RAW


def norm_cols(df):
    df = df.copy()
    df.columns = [re.sub(r"[^a-z0-9]", "", str(c).lower()) for c in df.columns]
    return df


def pick(df, *alts):
    for a in alts:
        if a in df.columns:
            return a
    return None


def parse_list(x):
    if isinstance(x, (list, tuple, np.ndarray)):
        return list(x)
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return []
    if isinstance(x, dict):
        return [x]
    if isinstance(x, str) and x.strip():
        for f in (json.loads, ast.literal_eval):
            try:
                v = f(x.strip())
                return list(v) if isinstance(v, (list, tuple)) else [v]
            except Exception:
                pass
    return []


def iter_pairs(x, valkeys=("amount", "scaling", "value")):
    """Yield (name, value) from Fan-API style [{'name':'Str','amount':12}] or {'Str':12}."""
    for item in parse_list(x):
        if isinstance(item, dict):
            if "name" in item:
                v = next((item[k] for k in valkeys if k in item), None)
                yield str(item["name"]), v
            else:
                for k, v in item.items():
                    yield str(k), v


def _read(path: Path):
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    with open(path, encoding="utf-8") as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        lst = next((v for v in obj.values() if isinstance(v, list)), [obj])
        obj = lst
    return pd.DataFrame(obj)


def load_raw(kind: str) -> pd.DataFrame:
    """Concatenate every csv/json under data/raw whose filename contains `kind` ('weapon' or 'boss')."""
    frames = []
    for p in sorted(Path(RAW).rglob("*")):
        if (p.suffix.lower() in (".csv", ".json") and kind in p.name.lower()
                and "docusaurus" not in str(p).lower()):
            try:
                df = _read(p)
            except Exception as e:
                print(f"  ! could not read {p}: {e}")
                continue
            df["_file"] = str(p.relative_to(RAW))
            df["_dlc"] = bool(re.search(r"erdtree|dlc|shadow", str(p).lower()))
            frames.append(df)
            print(f"  read {p.relative_to(RAW)}: {len(df)} rows")
    if not frames:
        raise FileNotFoundError(f"No '{kind}' files found in {RAW}. Run `python -m src.fetch_data` "
                                f"or drop Kaggle CSVs there (see README).")
    return pd.concat(frames, ignore_index=True)