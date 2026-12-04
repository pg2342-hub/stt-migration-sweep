"""Collect public GitHub files that call AssemblyAI, via the code search API (gh CLI)."""
import json, subprocess, time, sys, pathlib

QUERIES = [
    '"api.assemblyai.com/v2/realtime"',
    'RealtimeTranscriber assemblyai',
    'assemblyai lemur',
    'assemblyai word_boost',
    'assemblyai auto_chapters',
    'assemblyai summarization',
    'assemblyai speech_model',
    'assemblyai "universal-streaming"',
    '"agents.assemblyai.com"',
    '"streaming.assemblyai.com/v3"',
    '"import assemblyai"',
    '"from \'assemblyai\'"',
    '"api.assemblyai.com/v2/transcript"',
]
OUT = pathlib.Path("data/search_hits.jsonl")

def gh(args):
    for attempt in range(6):
        r = subprocess.run(["gh", "api", "-X", "GET", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout)
        if "rate limit" in r.stderr.lower() or "403" in r.stderr or "secondary" in r.stderr.lower():
            time.sleep(65); continue
        if "422" in r.stderr:  # past 1000 results
            return None
        time.sleep(5)
    sys.stderr.write(r.stderr); return None

def main():
    seen = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            h = json.loads(l); seen.add((h["repo"], h["path"]))
    with OUT.open("a") as f:
        for q in QUERIES:
            for page in range(1, 6):
                d = gh(["search/code", "-f", f"q={q}", "-f", "per_page=100", "-f", f"page={page}"])
                time.sleep(7)
                if not d or not d.get("items"):
                    break
                for it in d["items"]:
                    key = (it["repository"]["full_name"], it["path"])
                    if key in seen: continue
                    seen.add(key)
                    f.write(json.dumps({"repo": key[0], "path": key[1], "sha": it["sha"], "query": q}) + "\n")
                print(q, page, len(d["items"]), "total", d.get("total_count"), flush=True)
                if len(d["items"]) < 100: break

if __name__ == "__main__":
    main()
