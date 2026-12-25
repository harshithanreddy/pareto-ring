"""Download the Elden Ring Fan API JSON files from GitHub into data/raw/fan_api/.
Finds files via the GitHub tree API rather than hard-coding paths (repo layout may change)."""
import requests
from src.config import RAW

REPO = "deliton/eldenring-api"
TREE = f"https://api.github.com/repos/{REPO}/git/trees/HEAD?recursive=1"
RAWURL = f"https://raw.githubusercontent.com/{REPO}/HEAD/"


def main():
    r = requests.get(TREE, timeout=30)
    r.raise_for_status()
    paths = [t["path"] for t in r.json()["tree"] if t["type"] == "blob" and t["path"].endswith(".json")
             and any(k in t["path"].lower() for k in ("weapon", "boss"))]
    if not paths:
        print("No weapon/boss JSON found. Download the Kaggle CSVs manually into data/raw/ instead.")
        return
    out = RAW / "fan_api"
    out.mkdir(parents=True, exist_ok=True)
    for p in paths:
        name = p.replace("/", "__")
        resp = requests.get(RAWURL + p, timeout=60)
        resp.raise_for_status()
        (out / name).write_bytes(resp.content)
        print(f"saved {name} ({len(resp.content)/1e3:.0f} kB)")
    print("\nCandidate files saved. Note: file names must contain 'weapon' or 'boss' to be picked up.")


if __name__ == "__main__":
    main()
