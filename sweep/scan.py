"""Run the code checks on every downloaded file and write data/findings.json."""
import json, pathlib, datetime as dt
from .checks import check_file, vendored
from .fetch import HITS, local, META, EXTS

ACTIVE_SINCE = "2025-12-04"   # pushed in the 12 months before the sweep

def main():
    hits = [json.loads(l) for l in HITS.read_text().splitlines()]
    meta = json.loads(META.read_text())
    seen, files = set(), []
    for h in hits:
        k = (h["repo"], h["path"])
        if k in seen or not h["path"].endswith(EXTS):
            continue
        seen.add(k)
        p = local(*k)
        if not p.exists():
            continue
        text = p.read_text(errors="replace")
        if vendored(h["repo"], h["path"]) or "assemblyai" not in text.lower():
            continue
        findings, default_switch = check_file(h["path"], text)
        m = meta.get(h["repo"]) or {}
        active = bool(m) and not m.get("fork") and not m.get("archived") and (m.get("pushed_at") or "") >= ACTIVE_SINCE
        files.append({"repo": h["repo"], "path": h["path"], "local": str(p), "findings": findings,
                      "default_switch": default_switch, "active": active,
                      "stars": m.get("stargazers_count"), "pushed_at": m.get("pushed_at"),
                      "fork": m.get("fork"), "archived": m.get("archived")})
    out = {"swept_on": dt.date.today().isoformat(), "active_since": ACTIVE_SINCE, "files": files}
    pathlib.Path("data/findings.json").write_text(json.dumps(out, indent=1))
    print(len(files), "files;", sum(1 for f in files if f["findings"]), "flagged;",
          len({f["repo"] for f in files}), "repos")

if __name__ == "__main__":
    main()
