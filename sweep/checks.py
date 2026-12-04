"""Code checks for AssemblyAI integrations affected by the November 2026 model transition.

Every rule cites the AssemblyAI page (or SDK release) it is based on. Rules only look at
code lines, never comments, and each finding keeps the line number so a person can check it.
"""
import re
from dataclasses import dataclass, asdict

SRC_MODELS = "https://www.assemblyai.com/llms/models.md"
SRC_DEPR = "https://www.assemblyai.com/docs/getting-started/model-versions-and-deprecations"
SRC_V3 = "https://www.assemblyai.com/docs/streaming/guides/v2_to_v3_migration"
SRC_PYSDK = "https://pypi.org/project/assemblyai/1.10.11/"

# Severity, worst first
FAILS_NOW = "fails now"
FAILS_FEB1 = "stops working Feb 1, 2027"
RETIRING = "being retired, date not announced"
CHANGES = "deprecated or changes output"
SEVERITY_ORDER = [FAILS_NOW, FAILS_FEB1, RETIRING, CHANGES]


@dataclass
class Rule:
    id: str
    severity: str
    title: str
    why: str
    fix: str
    source: str
    langs: tuple
    pattern: str


RULES = [
    Rule("v2-streaming-url", FAILS_NOW,
         "Connects to the retired v2 streaming endpoint",
         "AssemblyAI lists wss://api.assemblyai.com/v2/realtime/ws as inactive; connections fail.",
         "Connect to wss://streaming.assemblyai.com/v3/ws with sample_rate and speech_model in the query, "
         "and read 'Turn' messages (end_of_turn) instead of PartialTranscript/FinalTranscript.",
         SRC_MODELS, ("py", "js"), r"api\.assemblyai\.com/v2/realtime/ws"),
    Rule("py-realtime-class", FAILS_NOW,
         "Uses the Python SDK's old RealtimeTranscriber",
         "RealtimeTranscriber is not in the current Python SDK (1.10.11), and the v2 endpoint it used is inactive.",
         "Use assemblyai.streaming.v3 StreamingClient with StreamingParameters(sample_rate=..., "
         "speech_model='assemblyai-stt-3-7-realtime' or '-realtime-agent').",
         SRC_PYSDK, ("py",), r"\bRealtimeTranscriber\b"),
    Rule("js-realtime-class", FAILS_NOW,
         "Uses the JS SDK's old realtime transcriber",
         "The JS SDK (4.43.5) still ships RealtimeTranscriber, but it defaults to the inactive v2 URL, "
         "so the code builds and then fails when it connects.",
         "Use client.streaming.transcriber({ sampleRate, speechModel: 'assemblyai-stt-3-7-realtime' }) "
         "and handle 'turn' events.",
         SRC_MODELS, ("js",),
         r"\.realtime\.(transcriber|createService)\s*\(|new\s+Realtime(Transcriber|Service)\s*\("),
    Rule("top-level-summarization", FAILS_NOW,
         "Turns on top-level summarization or auto_chapters",
         "AssemblyAI says these options return errors since October 20, 2026.",
         "Request summarization through Speech Understanding "
         "(speech_understanding.request.summarization with summary_type and effort) or an LLM Gateway call.",
         SRC_MODELS, ("py", "js"),
         r"""["']?\b(summarization|auto_chapters|autoChapters)\b["']?\s*[:=]\s*(True|true)\b"""),
    Rule("lemur", FAILS_NOW,
         "Calls LeMUR",
         "LeMUR was deprecated on March 31, 2026 in favor of LLM Gateway; the Python SDK dropped "
         "its Lemur class in 1.0.0 (August 2026) and the current JS SDK no longer has it, so the call fails on a current SDK.",
         "Send the transcript text to LLM Gateway (aai.LLMGateway().chat.completions.create(...) or the "
         "OpenAI-compatible base URL https://llm-gateway.assemblyai.com/v1).",
         SRC_MODELS, ("py", "js"),
         r"\bLemur\s*\(|\.lemur\.(task|summary|question|action_items|question_answer|purge_request_data)\b|lemur/v3"),
    Rule("retiring-streaming-model", FAILS_FEB1,
         "Pins a streaming model that retires February 1, 2027",
         "universal-streaming-english, universal-streaming-multilingual and universal-3-5-pro realtime were "
         "deprecated on November 17, 2026 and retire February 1, 2027.",
         "Set speech_model to 'assemblyai-stt-3-7-realtime' (transcripts, notetakers) or "
         "'assemblyai-stt-3-7-realtime-agent' (voice agents). Same endpoint and message protocol.",
         SRC_DEPR, ("py", "js"),
         r"universal[-_]streaming[-_](english|multilingual)|UNIVERSAL_STREAMING_(ENGLISH|MULTILINGUAL)"),
    Rule("voice-agent-api", RETIRING,
         "Uses the Voice Agent API, which is being retired",
         "AssemblyAI lists the Voice Agent API (wss://agents.assemblyai.com/v1/ws) as being retired.",
         "Rebuild on STT-3.7-Realtime-Agent + LLM Gateway + Text-to-Speech, using the LiveKit or Pipecat "
         "reference setups.",
         SRC_MODELS, ("py", "js"), r"agents\.assemblyai\.com"),
    Rule("deprecated-async-model", CHANGES,
         "Pins a deprecated pre-recorded model",
         "best, nano, slam-1, universal-3-pro and universal-3-5-pro are deprecated; AssemblyAI routes "
         "requests for retired models to the replacement, so accuracy, language coverage and price can change.",
         "Set speech_models=['assemblyai-stt-3-7', 'universal-2'] explicitly (STT-3.7 first, Universal-2 "
         "for the languages STT-3.7 does not cover).",
         SRC_DEPR, ("py", "js"),
         r"""SpeechModel\.(best|nano|slam_1)\b|speech_?[mM]odel["']?\s*[:=]\s*["'](best|nano|slam-1|universal-3-pro|universal-3-5-pro)["']"""),
    Rule("word-boost", CHANGES,
         "Uses word_boost",
         "word_boost is a Universal-2 parameter that STT-3.7 does not support; AssemblyAI says such a "
         "request can route to Universal-2.",
         "Move the terms to keyterms_prompt (a list of up to 1,000 phrases on STT-3.7).",
         SRC_MODELS, ("py", "js"), r"\bword_?[bB]oost\b"),
]

_COMPILED = [(r, re.compile(r.pattern)) for r in RULES]

# Signals that a file runs pre-recorded transcription (for the Dec 8 default-switch note)
_ASYNC_CALL = re.compile(r"\bTranscriber\s*\(|\.transcripts\.(transcribe|submit|create)\s*\(|api\.assemblyai\.com/v2/transcript\b")
_STREAMING_CTX = re.compile(r"streaming\.assemblyai\.com|v3/ws|RealTime|Realtime|realtime|StreamingClient|streaming\.transcriber|\.streaming\.v3")
_MODEL_SET = re.compile(r"speech_?[mM]odels?\b")

LANG_BY_EXT = {".py": "py", ".js": "js", ".ts": "js", ".mjs": "js", ".cjs": "js",
               ".jsx": "js", ".tsx": "js", ".ipynb": "py"}


VENDORED = re.compile(r"(^|/)(site-packages|node_modules[^/]*|venv|\.venv|env|\.env|virtualenv|dist|build|\.next|vendor"
                      r"|\.ipynb_checkpoints|__pycache__|outputs|datasets|snapshots|[^/]+-(main|master))/")
_LOG_LINE = re.compile(r"console\.(log|info|warn|error|debug)\s*\(|\bprint\s*\(|\blog(ger|ging)?\.(info|debug|warning|error)\s*\(")
_DEFINITION = re.compile(r"^\s*(class|interface|type)\s+\w+")
OWN_ORGS = ("assemblyai/", "assemblyai-solutions/", "assemblyai-examples/")


def vendored(repo, path):
    """True for copies of SDKs and build output, and for AssemblyAI's own repos (not customer code)."""
    return bool(VENDORED.search(path)) or repo.lower().startswith(OWN_ORGS)


def lang_of(path):
    for ext, lang in LANG_BY_EXT.items():
        if path.endswith(ext):
            return lang
    return None


def _code_lines(text, lang):
    """Yield (lineno, line) for lines that are not comments. Docstrings and block comments are skipped
    with a simple state machine; good enough for flagging, and every hit is shown for review."""
    in_block = False
    for i, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if lang == "js":
            if in_block:
                if "*/" in s:
                    in_block = False
                continue
            if s.startswith("/*"):
                in_block = "*/" not in s
                continue
            if s.startswith("//") or s.startswith("*"):
                continue
        else:
            if in_block:
                if '"""' in s or "'''" in s:
                    in_block = False
                continue
            if s.startswith('"""') or s.startswith("'''"):
                q = s[:3]
                if s.count(q) == 1:
                    in_block = True
                continue
            if s.startswith("#"):
                continue
        yield i, raw


def notebook_source(text):
    import json
    try:
        nb = json.loads(text)
    except Exception:
        return text
    out = []
    for c in nb.get("cells", []):
        if c.get("cell_type") == "code":
            src = c.get("source", "")
            out.append("".join(src) if isinstance(src, list) else src)
    return "\n".join(out)


def check_file(path, text):
    lang = lang_of(path)
    if not lang:
        return [], False
    if path.endswith(".ipynb"):
        text = notebook_source(text)
    findings = []
    lines = list(_code_lines(text, lang))
    for rule, rx in _COMPILED:
        if lang not in rule.langs:
            continue
        for n, line in lines:
            if _LOG_LINE.search(line) or _DEFINITION.match(line):
                continue  # a log message or the developer's own class is not a call to the API
            if rx.search(line):
                findings.append({"rule": rule.id, "severity": rule.severity, "line": n,
                                 "code": line.strip()[:200]})
                break  # one hit per rule per file is enough to act on
    code = "\n".join(l for _, l in lines)
    # universal-3-5-pro is deprecated on both APIs; in streaming code it retires Feb 1, 2027
    if _STREAMING_CTX.search(code):
        for x in findings:
            if x["rule"] == "deprecated-async-model" and "3-5-pro" in x["code"]:
                x["rule"], x["severity"] = "retiring-streaming-model", FAILS_FEB1
        seen, uniq = set(), []
        for x in findings:
            if x["rule"] not in seen:
                seen.add(x["rule"]); uniq.append(x)
        findings = uniq
    default_switch = bool(_ASYNC_CALL.search(code)) and not _MODEL_SET.search(code)
    return findings, default_switch


def rule_by_id(rid):
    return next(r for r in RULES if r.id == rid)


def rules_table():
    return [asdict(r) for r in RULES]
