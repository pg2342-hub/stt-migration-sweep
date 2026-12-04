import re
"""Builds docs/index.html from the sweep's own output (findings + drafted patches).

Usage: python3 docs/build_page.py
"""
import json, os, pathlib, sys, collections

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sweep.checks import RULES, SEVERITY_ORDER, FAILS_NOW, FAILS_FEB1, RETIRING, CHANGES, rule_by_id  # noqa: E402

# Opus 5.5 through the Message Batches API (half of list price), per million tokens
PRICE = {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00}
SRC_LABEL = {"llms/models.md": "AssemblyAI models reference", "model-versions-and-deprecations": "AssemblyAI deprecations page",
             "pypi.org": "Python SDK 1.10.11 on PyPI", "v2_to_v3_migration": "v2 to v3 migration guide"}

def src_label(u):
    return next((v for k, v in SRC_LABEL.items() if k in u), u)

def main():
    data = json.loads((ROOT / "data" / "findings.json").read_text())
    for f in data["files"]:  # findings.json predates the label rename; severity comes from the rule
        for x in f["findings"]:
            x["severity"] = CHANGES if x["severity"] == "changes behavior" else x["severity"]
    files = [f for f in data["files"] if f["active"]]
    by_repo = collections.defaultdict(list)
    for f in files:
        by_repo[f["repo"]].append(f)
    sev = {r: {x["severity"] for f in fs for x in f["findings"]} for r, fs in by_repo.items()}
    flagged = [r for r, s in sev.items() if s]
    ds_only = sum(1 for r, fs in by_repo.items() if not sev[r] and any(f["default_switch"] for f in fs))

    def state(feb1):
        c = collections.Counter()
        for r in by_repo:
            s = sev[r]
            if FAILS_NOW in s or (feb1 and FAILS_FEB1 in s): c["broken"] += 1
            elif FAILS_FEB1 in s or RETIRING in s: c["retiring"] += 1
            elif CHANGES in s: c["changes"] += 1
            else: c["ok"] += 1
        return dict(c)
    states = {"today": state(False), "feb1": state(True)}

    rules = []
    for r in RULES:
        n = len({f["repo"] for f in files if any(x["rule"] == r.id for x in f["findings"])})
        rules.append({"title": r.title, "severity": r.severity, "repos": n, "source": r.source, "source_label": src_label(r.source)})
    rules.sort(key=lambda r: (SEVERITY_ORDER.index(r["severity"]), -r["repos"]))

    queue, applies, cleared, patched = [], 0, 0, 0
    def redact(text, repo):
        """Keep projects unnamed: drop the owner and repo name tokens, and dashes the page style avoids."""
        common = {"voice", "agent", "agents", "audio", "course", "server", "python", "typescript", "desktop", "examples",
                  "platform", "speech", "text", "with", "assemblyai", "english", "project", "research", "labs", "open",
                  "source", "backend", "intelligence", "artificial", "langchain", "langgraph", "notebooks", "deepagents",
                  "flow", "second", "brain", "sales", "saas", "nextjs", "inngest", "clerk", "app", "transcribe", "edtech",
                  "waves", "extension", "composite", "effect", "rivet", "beacon", "riley", "smallest", "pieces", "active"}
        parts = {w for part in repo.split("/") for w in re.split(r"[-_.]", part) + [part, re.sub(r"(?i)[-_]?ai$", "", part)]
                 if len(w) > 3 and w.lower() not in common}
        for tok in sorted(parts, key=len, reverse=True):
            text = re.sub(re.escape(tok), "this project", text, flags=re.I)
        return text.replace("\u2014", "-").replace("\u2013", "-")
    for f in [f for f in data["files"] if f.get("patch_sample")]:
        key = f["repo"].replace("/", "__") + "__" + f["path"].replace("/", "__")
        pp = ROOT / "data" / "patches" / f"{key}.json"
        rec = json.loads(pp.read_text()) if pp.exists() else {"error": "not run"}
        worst = min(f["findings"], key=lambda x: SEVERITY_ORDER.index(x["severity"]))
        lang = "Python" if f["path"].endswith((".py", ".ipynb")) else ("TypeScript" if f["path"].endswith((".ts", ".tsx")) else "JavaScript")
        q = {"title": rule_by_id(worst["rule"]).title, "severity": worst["severity"], "lang": lang, "stars": f["stars"] or 0,
             "file": f["path"].split("/")[-1],
             "findings": [{"title": rule_by_id(x["rule"]).title, "severity": x["severity"], "line": x["line"], "code": x["code"]} for x in f["findings"]],
             "ready": False, "status": "", "checks": [], "diff": "", "note": "", "decision": ""}
        if "error" in rec:
            q["status"] = "No draft (" + rec["error"] + ")"
        else:
            c = rec["checks"]; patched += 1
            q["note"] = redact(rec.get("developer_note", ""), f["repo"]); q["decision"] = redact(rec.get("needs_developer_decision", ""), f["repo"])
            base = f["path"].split("/")[-1]
            q["diff"] = redact("\n".join(("--- a/" + base) if l.startswith("--- ") else ("+++ b/" + base) if l.startswith("+++ ") else l
                                  for l in c["diff"].split("\n")), f["repo"])
            ok_apply = c["applies"] and c["syntax_ok"]
            ok_clear = ok_apply and not c["rules_left"] and not c["new_rules"]
            applies += ok_apply; cleared += ok_clear
            q["checks"] = [["Edits apply", c["applies"]], ["Syntax check", c["syntax_ok"]],
                           ["All problems cleared" if not c["rules_left"] else f"{len(c['rules_left'])} left for a person", not c["rules_left"]],
                           ["No new problems", not c["new_rules"]]]
            q["ready"] = ok_clear
            if not ok_clear:
                q["status"] = "Needs a person: " + ("edits did not apply" if not c["applies"] else "syntax error" if not c["syntax_ok"] else "left for a person, path explained" if c["rules_left"] else "new problem found")
        queue.append(q)
    order = {FAILS_NOW: 0, FAILS_FEB1: 1, RETIRING: 2, CHANGES: 3}
    queue.sort(key=lambda q: (order[q["severity"]], not q["ready"], -q["stars"]))

    usage_p = ROOT / "data" / "batch_usage.json"
    usage = json.loads(usage_p.read_text()) if usage_p.exists() else {}
    cost = sum(usage.get(k, 0) * v for k, v in PRICE.items()) / 1e6
    prec = json.loads((ROOT / "data" / "precision_check.json").read_text())

    payload = {
        "totals": {"active": len(by_repo), "flagged": len(flagged), "default_switch_only": ds_only},
        "states": states, "rules": rules, "queue": queue,
        "timeline": [{"date": "2026-12-04", "label": "Dec 4, 2026", "event": "today", "n": states["today"]["broken"]},
                     {"date": "2026-12-08", "label": "Dec 8", "event": "default model switch", "n": states["today"]["broken"]},
                     {"date": "2027-02-01", "label": "Feb 1, 2027", "event": "streaming models retire", "n": states["feb1"]["broken"]}],
        "tlnote": f"Bars count active projects whose code stops working. On Dec 8 nothing new fails, but {ds_only} projects that set no model may get different output. The Voice Agent API is also being retired, with no date announced yet.",
        "eval": {"real": prec["real"], "sampled": prec["total"], "patched": patched, "applies": applies, "cleared": cleared,
                 "cost": f"{cost:.2f}",
                 "note": "Findings were drawn at random from active projects and read on the flagged line. A patch counts as cleared when its edits apply, the file passes a syntax check, the code checks no longer fire, and no new check fires. Patches were not run against the live API."},
        "datanote": f"Code comes from public GitHub repositories found with GitHub code search on {data['swept_on']}. Projects are shown by language, stars and file, not by name. Patch notes and diffs were drafted by Claude (Opus 5.5) and checked by code; none were sent or opened as pull requests.",
    }
    tpl = (ROOT / "docs" / "template.html").read_text()
    out = tpl.replace("/*DATA*/null", json.dumps(payload))
    (ROOT / "docs" / "index.html").write_text(out)
    print("wrote docs/index.html", len(out), "bytes;", states, "patched", patched, "cleared", cleared, f"${cost:.2f}")

if __name__ == "__main__":
    main()
