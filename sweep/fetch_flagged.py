"""Download only the files the sweep flagged in active repos (used by the patch workflow)."""
import json, pathlib
from .fetch import get

ROOT = pathlib.Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    data = json.loads((ROOT / "data" / "findings.json").read_text())
    todo = [f for f in data["files"] if f.get("patch_sample")]
    for f in todo:
        get(f["repo"], f["path"])
    print("downloaded", sum(1 for f in todo if (ROOT / f["local"]).exists()), "of", len(todo))
