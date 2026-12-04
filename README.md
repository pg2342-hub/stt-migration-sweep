# stt-migration-sweep

[![tests](https://github.com/pg2342-hub/stt-migration-sweep/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/stt-migration-sweep/actions/workflows/ci.yml)

AssemblyAI moved to its STT-3.7 models on November 17, 2026. Some older paths already fail (the v2 streaming socket, top-level summarization, LeMUR through the Python SDK), existing accounts with no model set switch to STT-3.7 on December 8, and the older streaming models retire on February 1, 2027.

This repo finds public code that calls AssemblyAI, checks it against that transition, and drafts a patch and a short note for the developer. An onboarding engineer reviews each draft before anything goes out.

**Demo:** https://pranavgudise.dev/stt-migration-sweep/

## What it found (swept 2026-12-04)

- 1,094 public projects that call AssemblyAI and were updated in the last 12 months.
- 468 of them have code the transition breaks or changes: 196 fail today, 91 stop working on February 1, 101 more use the Voice Agent API (being retired, 107 use it in all), and 80 pin a deprecated model or use `word_boost`, which STT-3.7 does not support.
- 170 more run pre-recorded transcription with no model set, so their output may change on December 8 if their account defaulted to Universal-3 Pro.
- Hand check: 36 of 40 randomly drawn findings were real (`data/precision_check.json`).

## How it works

1. `sweep/collect.py` runs GitHub code search for AssemblyAI calls (13 queries, up to 500 results each).
2. `sweep/fetch.py` downloads each file and the repo's public metadata.
3. `sweep/checks.py` runs nine code checks. Each one cites the AssemblyAI page or SDK release it is based on, skips comments, logs and vendored copies, and keeps the line number.
4. `sweep/scan.py` writes `data/findings.json`.
5. `sweep/select.py` picks a sample to patch: every rule, worst problems and most-used projects first.
6. `sweep/patch.py` sends each sampled file to Claude through the Message Batches API with the migration notes as a cached system prompt. Claude returns exact text edits and a note. Code then applies the edits, re-runs the checks, and syntax-checks the result. Only the diff is kept.
7. `sweep/verify.py` re-checks every published patch in CI.

Detection uses no model calls. Model spend goes only to the patch sample (see `data/batch_usage.json`).

## Run it yourself

```
python3 -m unittest discover -s tests
python3 -m sweep.collect     # needs the gh CLI, signed in
python3 -m sweep.fetch
python3 -m sweep.scan
python3 -m sweep.select
ANTHROPIC_API_KEY=... python3 -m sweep.patch submit
ANTHROPIC_API_KEY=... python3 -m sweep.patch collect
```

## Limits

GitHub code search returns at most 1,000 results per query, so this is a sample of public code, not a census. Private code is out of reach. Patches are drafts: nothing was run against the live API, and no pull requests were opened.
