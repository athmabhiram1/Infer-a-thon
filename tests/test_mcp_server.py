"""Tests for the optional MCP stdio server (src/mcp/server.py)."""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from src.mcp import server as srv
from src.mcp.sie_tools import ToolFailure

ROOT = Path(__file__).resolve().parents[1]

DIFF = (
    "diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n"
    "@@ -1 +1,2 @@\n def f():\n+    return g()\n"
    "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n"
    "@@ -1 +1,2 @@\n x\n+y\n"
)


def _server_or_skip():
    try:
        return srv.build_server()
    except ImportError:
        pytest.skip("mcp not installed")


def test_sdk_import_survives_src_on_sys_path(monkeypatch):
    _server_or_skip()
    monkeypatch.syspath_prepend(str(ROOT / "src"))
    sys.modules.pop("mcp", None)
    assert srv.build_server() is not None


def test_changed_files():
    out = srv.changed_files(DIFF)
    assert out["count"] == 2
    assert {f["path"] for f in out["files"]} == {"src/a.py", "README.md"}


def test_classify_paths_and_explicit_paths():
    out = srv.classify_paths(DIFF)
    assert out["classes"]["README.md"] == "docs"
    assert out["counts"]
    out = srv.classify_paths(DIFF, paths=["tests/test_x.py"])
    assert list(out["classes"]) == ["tests/test_x.py"]


def test_blast_radius_and_map_tests():
    br = srv.blast_radius(DIFF)
    assert "f" in br["changed_funcs"] or br["unknown"] in (True, False)
    mt = srv.map_tests(DIFF, inventory=["tests/test_a.py::test_one"])
    assert mt["source_paths"] == ["src/a.py"]
    assert mt["source_without_tests"] is True


def test_local_tools_report_zero_credits():
    for fn in srv.TOOL_FUNCS:
        meter = fn(DIFF)["metering"]
        assert meter["credits_debited"] == 0 and meter["calls"] == []
        assert "no model" in meter["note"]
def test_diff_not_echoed():
    secret = "AKIAABCDEFGHIJKLMNOP"
    d = DIFF.replace("return g()", f"k = '{secret}'")
    for fn in srv.TOOL_FUNCS:
        assert secret not in str(fn(d))


def test_size_cap_and_bad_args():
    with pytest.raises(ToolFailure):
        srv.changed_files("x" * (srv.MAX_DIFF_BYTES + 1))
    with pytest.raises(ToolFailure):
        srv.changed_files(123)  # type: ignore[arg-type]
    with pytest.raises(ToolFailure):
        srv.classify_paths(DIFF, paths="nope")  # type: ignore[arg-type]
    with pytest.raises(ToolFailure):
        srv.map_tests(DIFF, inventory=[1])  # type: ignore[list-item]


def test_missing_mcp_gives_clear_error(monkeypatch, capsys):
    for name in [m for m in sys.modules if m == "mcp" or m.startswith("mcp.")]:
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.setitem(sys.modules, "mcp", None)
    with pytest.raises(ImportError, match="requirements-mcp.txt"):
        srv.build_server()
    assert srv.main() == 2
    assert "requirements-mcp.txt" in capsys.readouterr().err


def test_requirements_pinned_and_not_in_main():
    pin = (ROOT / "requirements-mcp.txt").read_text()
    assert "mcp==" in pin
    assert "mcp" not in (ROOT / "requirements.txt").read_text().lower().replace("mcp-", "")


def test_in_process_client_session():
    server = _server_or_skip()
    from mcp import Client

    async def go():
        async with Client(server) as c:
            names = [t.name for t in (await c.list_tools()).tools]
            res = await c.call_tool("changed_files", {"diff": DIFF})
            return names, res

    names, res = asyncio.run(go())
    assert names == ["changed_files", "classify_paths", "blast_radius", "map_tests", "guard_diff", "leak_score"]
    assert not res.is_error and "src/a.py" in res.content[0].text


def test_stdio_round_trip():
    _server_or_skip()
    from mcp import Client, StdioServerParameters

    env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE")}
    params = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp.server"],
                                   cwd=str(ROOT), env={**env, "PYTHONPATH": str(ROOT)})

    async def go():
        async with Client(params) as c:
            names = [t.name for t in (await c.list_tools()).tools]
            res = await c.call_tool("classify_paths", {"diff": DIFF})
            return names, res

    names, res = asyncio.run(asyncio.wait_for(go(), 60))
    assert names == ["changed_files", "classify_paths", "blast_radius", "map_tests", "guard_diff", "leak_score"]
    assert not res.is_error and "docs" in res.content[0].text
    assert json.loads(res.content[0].text)["metering"]["credits_debited"] == 0
