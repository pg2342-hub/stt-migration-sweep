"""Download each hit file (default branch) and the repo's public metadata."""
import json, pathlib, subprocess, time, urllib.parse, urllib.request, concurrent.futures as cf

HITS = pathlib.Path("data/search_hits.jsonl")
FILES = pathlib.Path("data/files"); FILES.mkdir(parents=True, exist_ok=True)
META = pathlib.Path("data/repo_meta.json")
EXTS = (".py", ".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx", ".ipynb")

def local(repo, path):
    return FILES / repo.replace("/", "__") / path

def get(repo, path):
    p = local(repo, path)
    if p.exists():
        return
    url = f"https://raw.githubusercontent.com/{repo}/HEAD/" + urllib.parse.quote(path)
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = r.read()
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return
        except Exception:
            time.sleep(2)

def meta(repos):
    out = json.loads(META.read_text()) if META.exists() else {}
    todo = [r for r in repos if r not in out]
    batch = []
    def flush(b):
        q = " ".join(f"repo:{r}" for r in b)
        for _ in range(5):
            res = subprocess.run(["gh", "api", "-X", "GET", "search/repositories", "-f", f"q={q}", "-f", "per_page=100"],
                                 capture_output=True, text=True)
            if res.returncode == 0:
                for it in json.loads(res.stdout)["items"]:
                    out[it["full_name"]] = {k: it[k] for k in ("stargazers_count", "pushed_at", "fork", "archived", "description", "language", "html_url", "default_branch")}
                for r in b:
                    out.setdefault(r, None)  # not found (renamed/private)
                return
            time.sleep(30)
    for r in todo:
        batch.append(r)
        if len(" ".join(f"repo:{x}" for x in batch)) > 220:
            flush(batch[:-1]); batch = [r]; time.sleep(2.2)
    if batch: flush(batch)
    META.write_text(json.dumps(out, indent=1))
    return out

if __name__ == "__main__":
    hits = [json.loads(l) for l in HITS.read_text().splitlines()]
    hits = [h for h in hits if h["path"].endswith(EXTS)]
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda h: get(h["repo"], h["path"]), hits))
    print("files", sum(1 for h in hits if local(h["repo"], h["path"]).exists()), "of", len(hits))
    m = meta(sorted({h["repo"] for h in hits}))
    print("repos", len(m))
