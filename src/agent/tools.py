"""Read-only tools for the agentic triage sidecar (``src/agent/triage.py``).

Every tool is a thin wrapper over an existing deterministic function; nothing
here moves or changes gate logic. Tools take ``(args, ctx)`` and return a small
JSON-able dict. They never echo the raw diff, never write, and never call the
network unless a caller injects a client (``ctx["client"]``) for the PII/guard
tools when no gate result is available in ``ctx["sie_results"]``.

``ctx`` keys (all optional except ``diff``):
- ``diff``          unified diff text
- ``sie_results``   the gate's own guard result (``guard_label``, ``reasons``,
                    ``redacted_text``) so PII/guard tools reuse it, no new SIE call
- ``client``        SIE client used only if ``sie_results`` is absent
- ``eval_set``      leak eval set (default: ``evals/leak/eval_set.jsonl``)
- ``inventory``     pytest node ids for ``map_tests``
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

MAX_FILES = 50
MAX_PATHS_ARG = 50


class ToolArgError(ValueError):
    """The model supplied arguments that do not match the tool schema."""


@dataclass(frozen=True)
class AgentTool:
    name: str
    description: str
    parameters: dict
    fn: Callable[[dict, dict], dict]

    def schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": self.parameters}}


_NO_ARGS = {"type": "object", "properties": {}, "required": [],
            "additionalProperties": False}


def _parsed(ctx: dict):
    cached = ctx.get("_parsed")
    if cached is None:
        from src.gate.diffparse import parse_diff
        cached = parse_diff(ctx.get("diff") or "")
        ctx["_parsed"] = cached
    return cached


def _check_args(args: Any, allowed: set) -> dict:
    if args is None:
        return {}
    if not isinstance(args, dict):
        raise ToolArgError("arguments must be a JSON object")
    extra = set(args) - allowed
    if extra:
        raise ToolArgError(f"unexpected argument(s): {sorted(extra)}")
    return args


def _classes(ctx: dict) -> dict:
    from src.gate.router import classify_path
    out = {}
    for fd in _parsed(ctx).files[:MAX_FILES]:
        out[fd.path] = classify_path(fd.path, None if fd.binary else fd.changed_text())
    return out


# --- tools -----------------------------------------------------------------

def changed_files(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    parsed = _parsed(ctx)
    files = [{"path": fd.path, "status": fd.status, "binary": fd.binary,
              "added": len(fd.added_lines()), "removed": len(fd.removed_lines())}
             for fd in parsed.files[:MAX_FILES]]
    return {"count": len(parsed.files), "files": files,
            "parse_ok": parsed.ok, "errors": list(parsed.errors)[:3]}


def classify_paths(args: dict, ctx: dict) -> dict:
    args = _check_args(args, {"paths"})
    classes = _classes(ctx)
    paths = args.get("paths")
    if paths is not None:
        if (not isinstance(paths, list) or len(paths) > MAX_PATHS_ARG
                or not all(isinstance(p, str) for p in paths)):
            raise ToolArgError("paths must be a list of strings")
        from src.gate.router import classify_path
        classes = {p: classes.get(p) or classify_path(p) for p in paths}
    counts: dict = {}
    for c in classes.values():
        counts[c] = counts.get(c, 0) + 1
    return {"classes": classes, "counts": counts}


def blast_radius(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    from src.gate import router
    changed: set = set()
    sources: dict = {}
    unparseable = []
    for fd in _parsed(ctx).files[:MAX_FILES]:
        cat = router.classify_path(fd.path, None if fd.binary else fd.changed_text())
        if cat in ("source", "auth") and fd.path.endswith(".py") and not fd.binary:
            names, bad, snips = router._funcs_in_file(fd)
            if bad:
                unparseable.append(fd.path)
            changed.update(names)
            sources.update(snips)
    br = router.blast_radius(changed, router.build_graph(sources))
    return {"changed_funcs": sorted(changed)[:20], "size": br["size"],
            "affected_funcs": br["funcs"][:20], "unknown": br["unknown"],
            "python_unparseable": unparseable[:5]}


def _gate_guard(ctx: dict) -> dict:
    """The gate's own guard result if present, else one freeze_or_pass call."""
    res = ctx.get("sie_results")
    if isinstance(res, dict) and res.get("guard_label") is not None:
        return res
    cached = ctx.get("_guard")
    if cached is None:
        from src.gate.freeze_leak import freeze_or_pass
        d = freeze_or_pass(ctx.get("diff") or "", client=ctx.get("client"))
        cached = {"guard_label": d.guard_label, "reasons": list(d.reasons),
                  "redacted_text": d.redacted_text, "pii_spans": list(d.pii_spans)}
        ctx["_guard"] = cached
    return cached


def check_pii(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    res = _gate_guard(ctx)
    reasons = [r for r in (res.get("reasons") or []) if isinstance(r, str)]
    red = res.get("redacted_text")
    diff = ctx.get("diff") or ""
    return {"pii_found": "pii_redacted" in reasons or bool(res.get("pii_spans")),
            "frozen": red == "[REDACTED]",
            "text_changed_by_redaction": isinstance(red, str) and bool(red) and red != diff,
            "reasons": reasons[:6]}  # labels only, never raw values


def guard_vote(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    res = _gate_guard(ctx)
    label = res.get("guard_label")
    return {"label": label if label in ("safe", "unsafe", "error") else "error"}


def find_duplicate(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    from src.freezer.leak import load_eval_set, verbatim_hits
    eval_set = ctx.get("eval_set")
    if eval_set is None:
        eval_set = load_eval_set()
    hits = verbatim_hits(ctx.get("diff") or "", eval_set)
    return {"verbatim_hits": len(hits),
            "hits": [{"type": h.get("type"), "eval_id": h.get("eval_id")} for h in hits[:5]]}


def map_tests(args: dict, ctx: dict) -> dict:
    _check_args(args, set())
    from src.gate import router
    classes = _classes(ctx)
    code = [p for p, c in classes.items() if c in ("source", "auth")]
    touched = [p for p, c in classes.items() if c == "tests" and p.endswith(".py")]
    tests = router.map_tests(code, touched, ctx.get("inventory")) if (code or touched) else []
    return {"source_paths": code[:20], "touched_tests": touched[:20],
            "tests": tests[:20], "source_without_tests": bool(code) and not touched}


TOOLS: tuple = (
    AgentTool("changed_files",
              "List changed files with status (add/modify/delete/rename), binary flag and "
              "added/removed counts. Relevant for dependency or lockfile changes, large or "
              "mixed diffs, or when the summary is unclear. Cheap; pair with guard_vote for "
              "dependency bumps.", _NO_ARGS, changed_files),
    AgentTool("classify_paths",
              "Classify changed paths as lockfile, manifest, ci, tests, docs, auth or source "
              "with the gate's deterministic rules. Relevant when paths touch auth/security "
              "code or plain source code. Not needed for pure PII/config questions. Optional "
              "'paths' to classify specific paths.",
              {"type": "object", "properties": {"paths": {
                  "type": "array", "items": {"type": "string"},
                  "description": "Optional paths to classify; default is every changed file."}},
               "required": [], "additionalProperties": False}, classify_paths),
    AgentTool("blast_radius",
              "Estimate which Python functions are affected via a reverse call-graph walk "
              "from the changed functions. Relevant for auth/security paths and core source "
              "changes that other code calls. 'unknown' true means the graph is empty, which "
              "is a risk, not a zero. Skip for docs, config or dependency changes.",
              _NO_ARGS, blast_radius),
    AgentTool("check_pii",
              "Report whether the diff contained PII or secrets that the gate redacted or "
              "froze. Returns labels only, never the values. Relevant when pii_signal is yes "
              "or the change touches config, data files, fixtures or credentials-like names. "
              "Skip for plain code with no PII signal.", _NO_ARGS, check_pii),
    AgentTool("guard_vote",
              "Return the safety guard model's label for the diff: safe, unsafe or error "
              "(error means the guard could not decide). Relevant for dependency, lockfile or "
              "manifest changes and any content that could carry injection or malicious "
              "payloads.", _NO_ARGS, guard_vote),
    AgentTool("find_duplicate",
              "Check whether added lines copy test strings or golden patches from the "
              "frozen evaluation set (verbatim contamination). Relevant when the diff adds "
              "tests, fixtures or large code blocks, or contains config/PII-like data that "
              "might be copied from known data.", _NO_ARGS, find_duplicate),
    AgentTool("map_tests",
              "Map changed source files to the test files that should run by naming "
              "convention, and flag source changes with no test changes. Relevant for plain "
              "source changes, especially when tests_changed is no. Skip for docs, config "
              "or lockfile-only changes.", _NO_ARGS, map_tests),
)

TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def tool_schemas() -> list:
    """OpenAI-style ``tools=`` list for the 7 read-only tools."""
    return [t.schema() for t in TOOLS]


def run_tool(name: str, args: Any, ctx: dict) -> dict:
    """Dispatch one tool. Raises ``ToolArgError`` for unknown tool or bad args."""
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        raise ToolArgError(f"unknown tool: {name}")
    return tool.fn(args if args is not None else {}, ctx)
