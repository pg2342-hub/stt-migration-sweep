"""Draft a patch and a developer note for each flagged file, with Claude via the Message Batches API.

Usage:
  python -m sweep.patch submit   # builds requests for flagged files without a patch yet, submits one batch
  python -m sweep.patch collect  # waits for the batch, validates every patch, writes data/patches/*.json

Cost controls: the migration notes are a cached system prefix shared by every request; the batch
runs at half price; files are only sent when a code check already flagged them, and each file is
sent once (results are kept on disk and never re-requested).
"""
import difflib, hashlib, json, pathlib, subprocess, sys, tempfile, time

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from .checks import check_file, rule_by_id

MODEL = "claude-opus-5-5"
ROOT = pathlib.Path(__file__).resolve().parent.parent
FINDINGS = ROOT / "data" / "findings.json"
PATCHES = ROOT / "data" / "patches"
BATCH_ID = ROOT / "data" / "batch_id.txt"
NOTES = (ROOT / "sweep" / "migration_notes.md").read_text()
MAX_CHARS = 60_000

SYSTEM = f"""You are a forward deployed engineer at AssemblyAI helping a customer's developer move their code
through the November 2026 model transition. You get one file from a public repository and the
problems a code check found in it. Return the patch as exact text edits and a short note to the developer.

Rules:
- Each edit replaces old_text with new_text. old_text must be copied exactly from the file (same
  whitespace and indentation) and must appear exactly once; include a line or two of context if needed.
  Keep edits as small as possible. Edits are applied in order.
- Change only what the listed problems need. Keep the developer's structure, names, style and
  comments. Do not reformat, reorder imports you did not touch, or add features.
- Use only APIs described in the migration notes below. If a fix needs something the notes do
  not cover, or needs a decision only the developer can make (for example which LLM model to use),
  make the smallest safe change and say what they must decide in the note.
- If a problem cannot be fixed inside this one file (for example the Voice Agent API, which needs a
  rebuild), leave that code unchanged, set fixed=false for it, and explain the path in the note.
- The note is 2 to 4 plain sentences a busy developer would read: what will break or change and when,
  what the patch does, and anything they must check (for example a sample rate). No greeting, no
  sign-off, no marketing.

Migration notes:
{NOTES}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "edits": {"type": "array", "items": {"type": "object", "properties": {
            "old_text": {"type": "string"}, "new_text": {"type": "string"}},
            "required": ["old_text", "new_text"], "additionalProperties": False}},
        "fixes": {"type": "array", "items": {"type": "object", "properties": {
            "rule": {"type": "string"}, "fixed": {"type": "boolean"}, "what_changed": {"type": "string"}},
            "required": ["rule", "fixed", "what_changed"], "additionalProperties": False}},
        "developer_note": {"type": "string"},
        "needs_developer_decision": {"type": "string"},
    },
    "required": ["edits", "fixes", "developer_note", "needs_developer_decision"],
    "additionalProperties": False,
}


def key(f):
    return f["repo"].replace("/", "__") + "__" + f["path"].replace("/", "__")


def targets():
    data = json.loads(FINDINGS.read_text())
    out = []
    for f in data["files"]:
        if not f.get("patch_sample"):
            continue
        if (PATCHES / f"{key(f)}.json").exists():
            continue
        text = (ROOT / f["local"]).read_text(errors="replace")
        if len(text) > MAX_CHARS:
            continue
        out.append((f, text))
    return out


def cid(f):
    return hashlib.md5(key(f).encode()).hexdigest()


def user_prompt(f, text):
    probs = "\n".join(
        f"- {x['rule']} (line {x['line']}): {rule_by_id(x['rule']).title}. {rule_by_id(x['rule']).why} Fix: {rule_by_id(x['rule']).fix}"
        for x in f["findings"])
    lang = "python" if f["path"].endswith((".py", ".ipynb")) else "javascript/typescript"
    return f"Repository: {f['repo']}\nFile: {f['path']} ({lang})\n\nProblems found:\n{probs}\n\nFile contents:\n```\n{text}\n```"


def submit():
    client = anthropic.Anthropic()
    reqs, id_map = [], {}
    for f, text in targets():
        if f["path"].endswith(".ipynb"):
            continue  # notebooks are reported, not patched
        id_map[cid(f)] = key(f)
        reqs.append(Request(custom_id=cid(f), params=MessageCreateParamsNonStreaming(
            model=MODEL, max_tokens=16000,
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user_prompt(f, text)}])))
    if not reqs:
        print("nothing to submit"); return
    batch = client.messages.batches.create(requests=reqs)
    BATCH_ID.write_text(json.dumps({"id": batch.id, "ids": id_map}))
    print("submitted", batch.id, len(reqs))


def syntax_ok(path, src):
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / pathlib.Path(path).name
        p.write_text(src)
        if path.endswith(".py"):
            r = subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True, text=True)
        elif path.endswith((".js", ".mjs", ".cjs")):
            r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
        elif path.endswith((".ts", ".tsx", ".jsx")):
            r = subprocess.run(["npx", "--yes", "esbuild@0.24.0", str(p), "--log-level=error"],
                               capture_output=True, text=True)
        else:
            return True, ""
        return r.returncode == 0, (r.stderr or "")[-400:]


def apply_edits(original, edits):
    text = original
    for i, e in enumerate(edits):
        n = text.count(e["old_text"])
        if n != 1:
            return None, f"edit {i + 1}: old_text found {n} times"
        text = text.replace(e["old_text"], e["new_text"], 1)
    return text, ""


def validate(f, original, out):
    """Code checks on the model's patch, before anyone reads it."""
    patched, err = apply_edits(original, out["edits"])
    if patched is None:
        return {"applies": False, "apply_error": err, "syntax_ok": False, "syntax_error": "",
                "rules_cleared": [], "rules_left": sorted({x["rule"] for x in f["findings"]}),
                "new_rules": [], "claims_match_checks": False, "changed_lines": 0, "diff": ""}
    before = {x["rule"] for x in f["findings"]}
    after = {x["rule"] for x in check_file(f["path"], patched)[0]}
    claimed_fixed = {x["rule"] for x in out["fixes"] if x["fixed"]}
    ok_syntax, err = syntax_ok(f["path"], patched)
    diff = list(difflib.unified_diff(original.splitlines(), patched.splitlines(),
                                     f"a/{f['path']}", f"b/{f['path']}", lineterm=""))
    changed = sum(1 for l in diff if l.startswith(("+", "-")) and not l.startswith(("+++", "---")))
    return {
        "applies": True, "apply_error": "",
        "syntax_ok": ok_syntax, "syntax_error": err,
        "rules_cleared": sorted(before - after),
        "rules_left": sorted(before & after),
        "new_rules": sorted(after - before),
        "claims_match_checks": claimed_fixed <= (before - after),
        "changed_lines": changed,
        "diff": "\n".join(diff),
    }


def collect():
    client = anthropic.Anthropic()
    meta = json.loads(BATCH_ID.read_text())
    while client.messages.batches.retrieve(meta["id"]).processing_status != "ended":
        time.sleep(60)
    files = {key(f): f for f in json.loads(FINDINGS.read_text())["files"]}
    PATCHES.mkdir(parents=True, exist_ok=True)
    usage = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    for res in client.messages.batches.results(meta["id"]):
        k = meta["ids"].get(res.custom_id)
        f = files.get(k)
        if not f:
            continue
        rec = {"repo": f["repo"], "path": f["path"], "findings": f["findings"]}
        if res.result.type != "succeeded":
            rec["error"] = res.result.type
        else:
            msg = res.result.message
            u = msg.usage
            usage["input"] += u.input_tokens; usage["output"] += u.output_tokens
            usage["cache_read"] += u.cache_read_input_tokens or 0
            usage["cache_write"] += u.cache_creation_input_tokens or 0
            if msg.stop_reason != "end_turn":
                rec["error"] = f"stop_reason={msg.stop_reason}"
            else:
                out = json.loads(next(b.text for b in msg.content if b.type == "text"))
                original = (ROOT / f["local"]).read_text(errors="replace")
                rec.update(out); rec["checks"] = validate(f, original, out)
                rec.pop("edits")  # keep only the diff: the full file is the developer's code, not ours
        (PATCHES / f"{k}.json").write_text(json.dumps(rec, indent=1))
    (ROOT / "data" / "batch_usage.json").write_text(json.dumps(usage, indent=1))
    print("collected", usage)


if __name__ == "__main__":
    {"submit": submit, "collect": collect}[sys.argv[1]]()
