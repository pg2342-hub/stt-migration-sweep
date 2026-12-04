"""Pick the files that get a drafted patch: a spread across every rule, worst problems and
most-used projects first, one file per repo. Detection covers every file; patches are a sample
so the model spend stays small."""
import json, pathlib, collections
from .checks import SEVERITY_ORDER, RULES

ROOT = pathlib.Path(__file__).resolve().parent.parent
PER_RULE = {"voice-agent-api": 2}
DEFAULT_PER_RULE = 6
MAX_CHARS = 40_000

def main():
    path = ROOT / "data" / "findings.json"
    data = json.loads(path.read_text())
    files = data["files"]
    for f in files:
        f["patch_sample"] = False
    cand = [f for f in files if f["active"] and f["findings"] and not f["path"].endswith(".ipynb")
            and (ROOT / f["local"]).exists() and len((ROOT / f["local"]).read_text(errors="replace")) <= MAX_CHARS]
    def worst(f): return min(SEVERITY_ORDER.index(x["severity"]) for x in f["findings"])
    def primary(f): return min(f["findings"], key=lambda x: SEVERITY_ORDER.index(x["severity"]))["rule"]
    cand.sort(key=lambda f: (worst(f), -(f["stars"] or 0), f["repo"], f["path"]))
    taken, per = set(), collections.Counter()
    for f in cand:
        r = primary(f)
        if f["repo"] in taken or per[r] >= PER_RULE.get(r, DEFAULT_PER_RULE):
            continue
        f["patch_sample"] = True; taken.add(f["repo"]); per[r] += 1
    path.write_text(json.dumps(data, indent=1))
    print(sum(per.values()), dict(per))

if __name__ == "__main__":
    main()
