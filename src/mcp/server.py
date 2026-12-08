"""Thin MCP stdio server over the read-only triage tools in ``src/agent/tools.py``.

Exposes four deterministic tools that need no SIE key and no network:
``changed_files``, ``classify_paths``, ``blast_radius``, ``map_tests``. Each takes
unified-diff text and returns the same small JSON dict the agent loop sees. The
raw diff is never echoed back. The ``mcp`` package is optional: install it with
``pip install -r requirements-mcp.txt``.

Run: ``python -m src.mcp.server`` (stdio transport; stdout carries the protocol).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from src.agent import tools as _tools

MAX_DIFF_BYTES = 1_000_000  # 1 MB cap on the diff argument

INSTALL_HINT = (
    "The optional 'mcp' package is not installed. "
    "Install it with: pip install -r requirements-mcp.txt"
)


def _ctx(diff: str, **extra) -> dict:
    if not isinstance(diff, str):
        raise ValueError("diff must be a string")
    if len(diff.encode("utf-8", "replace")) > MAX_DIFF_BYTES:
        raise ValueError(f"diff exceeds the {MAX_DIFF_BYTES} byte limit")
    ctx = {"diff": diff}
    ctx.update({k: v for k, v in extra.items() if v is not None})
    return ctx


def _run(name: str, args: dict, ctx: dict) -> dict:
    try:
        return _tools.run_tool(name, args, ctx)
    except _tools.ToolArgError as e:
        raise ValueError(str(e)) from None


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
        raise ValueError("inventory must be a list of at most 5000 strings")
    return _run("map_tests", {}, _ctx(diff, inventory=inventory))


TOOL_FUNCS = (changed_files, classify_paths, blast_radius, map_tests)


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
        from mcp.types import ToolAnnotations
    finally:
        sys.path[:] = saved
    return MCPServer, ToolAnnotations


def build_server():
    """Create the MCP server. Raises ImportError with an install hint if mcp is missing."""
    try:
        MCPServer, ToolAnnotations = _import_sdk()
    except ImportError as e:  # pragma: no cover - exercised via test with mcp blocked
        raise ImportError(INSTALL_HINT) from e
    server = MCPServer("batongate-triage")
    ro = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                         idempotentHint=True, openWorldHint=False)
    for fn in TOOL_FUNCS:
        server.tool(annotations=ro)(fn)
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
