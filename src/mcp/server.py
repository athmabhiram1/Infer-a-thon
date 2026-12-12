"""Thin MCP stdio server over the read-only tools of BatonGate's triage and gate code.

Four deterministic tools need no SIE key and no network: ``changed_files``,
``classify_paths``, ``blast_radius``, ``map_tests`` (``src/agent/tools.py``).
Two tools call SIE and need ``SIE_API_KEY``: ``guard_diff`` (PII extract plus
guard vote) and ``leak_score`` (embedding scan against the frozen eval corpus);
see ``src/mcp/sie_tools.py``. Each takes unified-diff text and returns a small
JSON dict with a ``metering`` block. The raw diff is never echoed back and no
tool writes to disk. The ``mcp`` package is optional: install it with
``pip install -r requirements-mcp.txt``.

Run: ``python -m src.mcp.server`` (stdio transport; stdout carries the protocol).
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path
from typing import Optional

from src.agent import tools as _tools
from src.mcp import sie_tools
from src.mcp.sie_tools import ToolFailure

MAX_DIFF_BYTES = 1_000_000  # 1 MB cap on the diff argument

INSTALL_HINT = (
    "The optional 'mcp' package is not installed. "
    "Install it with: pip install -r requirements-mcp.txt"
)


def _checked(diff: str) -> str:
    if not isinstance(diff, str):
        raise ToolFailure("diff must be a string")
    if len(diff.encode("utf-8", "replace")) > MAX_DIFF_BYTES:
        raise ToolFailure(f"diff exceeds the {MAX_DIFF_BYTES} byte limit")
    return diff
def _ctx(diff: str, **extra) -> dict:
    ctx = {"diff": _checked(diff)}
    ctx.update({k: v for k, v in extra.items() if v is not None})
    return ctx


LOCAL_METERING = {
    "receipts": 0, "credits_debited": 0, "calls": [],
    "note": "local deterministic tool: no model used, no network call",
}
def _run(name: str, args: dict, ctx: dict) -> dict:
    try:
        out = _tools.run_tool(name, args, ctx)
    except _tools.ToolArgError as e:
        raise ToolFailure(str(e)) from None
    return {**out, "metering": dict(LOCAL_METERING)}


def changed_files(diff: str) -> dict:
    """List files changed by a unified diff: path, status, binary flag, added/removed counts."""
    return _run("changed_files", {}, _ctx(diff))


def classify_paths(diff: str, paths: Optional[list[str]] = None) -> dict:
    """Classify changed paths (lockfile, manifest, ci, tests, docs, auth, source). Optional explicit paths."""
    args = {"paths": paths} if paths is not None else {}
    return _run("classify_paths", args, _ctx(diff))


def blast_radius(diff: str) -> dict:
    """Estimate Python functions affected by the diff via a reverse call-graph walk."""
    return _run("blast_radius", {}, _ctx(diff))


def map_tests(diff: str, inventory: Optional[list[str]] = None) -> dict:
    """Map changed source files to the tests that should run. Optional pytest node ids as inventory."""
    if inventory is not None and (
            not isinstance(inventory, list) or len(inventory) > 5000
            or not all(isinstance(i, str) for i in inventory)):
        raise ToolFailure("inventory must be a list of at most 5000 strings")
    return _run("map_tests", {}, _ctx(diff, inventory=inventory))


def guard_diff(diff: str) -> dict:
    """Run the gate's PII extract (gliner2) and safety guard vote (Qwen3Guard) on a diff via SIE. Returns guard label, PII label names (never the values), action, reasons and metering. Needs SIE_API_KEY."""
    return sie_tools.guard_diff(_checked(diff))
def leak_score(diff: str) -> dict:
    """Score how close a diff is to the frozen eval corpus (bge-m3 embeddings via SIE, plus a verbatim check). Returns leak score, verdict, nearest corpus id, verbatim hit count and metering. Needs SIE_API_KEY."""
    return sie_tools.leak_score(_checked(diff))
TOOL_FUNCS = (changed_files, classify_paths, blast_radius, map_tests)
SIE_TOOL_FUNCS = (guard_diff, leak_score)


def _import_sdk():
    """Import the real ``mcp`` SDK even if ``src/`` is on sys.path.

    Some callers put ``src`` itself on sys.path, where this package (``src/mcp``)
    would shadow the SDK. Drop that entry for the import and evict a shadowing module.
    """
    own = Path(__file__).resolve().parent
    mod = sys.modules.get("mcp")
    if mod is not None and getattr(mod, "__file__", None) \
            and Path(mod.__file__).resolve().parent == own:
        for name in [m for m in sys.modules if m == "mcp" or m.startswith("mcp.")]:
            del sys.modules[name]
    saved = sys.path[:]
    sys.path[:] = [p for p in saved if Path(p or ".").resolve() != own.parent]
    try:
        import mcp  # parent first: cached 'mcp.*' submodules can outlive it
        from mcp.server import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import ToolAnnotations
    finally:
        sys.path[:] = saved
    return MCPServer, ToolAnnotations, ToolError


def _report_failures(fn, tool_error):
    """Show anticipated failures to the caller; the SDK hides every other exception's text."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolFailure as e:
            raise tool_error(str(e)) from None
    return run
def build_server():
    """Create the MCP server. Raises ImportError with an install hint if mcp is missing."""
    try:
        MCPServer, ToolAnnotations, ToolError = _import_sdk()
    except ImportError as e:  # pragma: no cover - exercised via test with mcp blocked
        raise ImportError(INSTALL_HINT) from e
    server = MCPServer("batongate-triage")
    local = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)
    networked = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                idempotentHint=True, openWorldHint=True)
    for funcs, annotations in ((TOOL_FUNCS, local), (SIE_TOOL_FUNCS, networked)):
        for fn in funcs:
            server.tool(annotations=annotations)(_report_failures(fn, ToolError))
    return server


def main() -> int:
    try:
        server = build_server()
    except ImportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    server.run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
