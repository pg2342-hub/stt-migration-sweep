"""Offline re-check of every published patch: the lines a patch adds must not trigger a check,
and each record must carry its validation results. Runs in CI on every push."""
import json, pathlib, sys
from .checks import check_file

ROOT = pathlib.Path(__file__).resolve().parent.parent

def main():
    bad, n = [], 0
    for p in sorted((ROOT / "data" / "patches").glob("*.json")):
        rec = json.loads(p.read_text()); n += 1
        if "error" in rec:
            continue
        c = rec.get("checks") or {}
        for k in ("syntax_ok", "rules_cleared", "rules_left", "new_rules", "diff"):
            if k not in c:
                bad.append(f"{p.name}: missing {k}")
        added = "\n".join(l[1:] for l in c.get("diff", "").splitlines() if l.startswith("+") and not l.startswith("+++"))
        hits = check_file(rec["path"], added)[0]
        if hits:
            bad.append(f"{p.name}: added lines trigger {[h['rule'] for h in hits]}")
    print(f"{n} patch records checked, {len(bad)} problems")
    for b in bad: print(" ", b)
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
