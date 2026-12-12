"""Hermetic tests for the SIE-backed MCP tools (src/mcp/sie_tools.py).

No test reaches the network: SIE calls go to fake clients, and an autouse
fixture clears credentials so a stray real call fails with the no-key error.
"""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.freezer.leak import load_eval_set
from src.mcp import server as srv
from src.mcp import sie_tools

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_LINE = "bucket[\"tokens\"] = min(capacity_tokens, bucket[\"tokens\"] + elapsed * rate_per_second)"
DIFF = (
    "diff --git a/app/math_utils.py b/app/math_utils.py\n--- a/app/math_utils.py\n"
    "+++ b/app/math_utils.py\n@@ -1,2 +1,4 @@\n def add(a, b):\n     return a + b\n"
    "+def clamp(x, lo, hi):\n+    return max(lo, min(x, hi))\n"
)
NAME = "Zorblax Quimby"
PII_DIFF = DIFF + f"+# owner: {NAME}\n"
REQUEST = {"served_by": "local", "usage": {"input_tokens": 9, "credits_charged": 2},
           "credits_debited": 2}


@pytest.fixture(autouse=True)
def no_ambient_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    monkeypatch.delenv("SIE_BASE_URL", raising=False)
    monkeypatch.setattr(sie_tools, "ENV_FILES", (tmp_path / "absent.env",))


class FakeSie:
    """Stands in for the SIE client: extract + guard chat + encode."""

    def __init__(self, entities=(), guard="Safety: Safe\nCategories: None",
                 request=REQUEST, fail=None):
        self.entities, self.guard, self.request, self.fail = list(entities), guard, request, fail
        self.calls = []

    def _request(self):
        return {"request": self.request} if self.request is not None else {}

    def extract(self, model, item, labels=None):
        self.calls.append("extract")
        text = item["text"]
        rows = [{"label": lbl, "score": 0.99, "start": text.index(mention),
                 "end": text.index(mention) + len(mention)} for lbl, mention in self.entities]
        return {"entities": rows, **self._request()}

    def chat_completions(self, model, messages, **kwargs):
        self.calls.append("chat")
        return {"choices": [{"message": {"content": self.guard}}], **self._request()}

    def encode(self, model, items):
        self.calls.append("encode")
        if self.fail:
            raise self.fail
        return [{"dense": [1.0, 0.0] if "clamp" in item["text"] else [0.0, 1.0],
                 **self._request()} for item in items]


def _all_text(result) -> str:
    return json.dumps(result)


def test_guard_diff_reports_labels_not_values():
    fake = FakeSie(entities=[("person", NAME)])
    out = sie_tools.guard_diff(PII_DIFF, client=fake)
    assert out["guard_label"] == "safe" and out["action"] == "redact_and_pass"
    assert out["pii_labels"] == ["person"]
    assert out["reasons"] == ["pii_redacted"]
    assert fake.calls == ["extract", "chat"]
    text = _all_text(out)
    assert NAME not in text and "clamp" not in text and "redacted_text" not in out


def test_guard_diff_metering_is_exactly_what_the_provider_reported():
    out = sie_tools.guard_diff(DIFF, client=FakeSie())
    meter = out["metering"]
    assert meter["receipts"] == 2 and len(meter["calls"]) == 2
    assert meter["credits_debited"] == 4
    # the gate stamps model and role at each call site; the MCP sanitizer must keep them
    assert meter["calls"][0] == {**REQUEST, "model": "fastino/gliner2-large-v1", "role": "pii_ner"}
    assert meter["calls"][1] == {**REQUEST, "model": "Qwen/Qwen3Guard-Gen-4B", "role": "guard_qwen"}
    assert out["models"]
    # labelled list-price estimate: pii_ner is priced from input tokens; the guard call
    # reports no output tokens in the fake, so it is counted as unpriced, never zero
    est = meter["cost_estimate"]
    assert est["basis"] == "list_price_equivalent" and est["as_of"] and est["source"]
    assert est["priced_calls"] == 1 and est["unpriced_calls"] == 1
    assert est["usd"] == pytest.approx(9 * 0.186 / 1_000_000, abs=1e-8)


def test_credits_are_unknown_when_the_provider_reports_none():
    out = sie_tools.guard_diff(DIFF, client=FakeSie(request={"served_by": "remote"}))
    meter = out["metering"]
    assert meter["credits_debited"] is None
    assert "unknown" in meter["note"]
    out = sie_tools.guard_diff(DIFF, client=FakeSie(request=None))
    assert out["metering"]["receipts"] == 0 and out["metering"]["credits_debited"] is None


def test_guard_diff_secret_is_decided_locally_without_a_sie_call():
    fake = FakeSie()
    out = sie_tools.guard_diff(DIFF + "+KEY = 'AKIAABCDEFGHIJKLMNOP'\n", client=fake)
    assert out["action"] == "freeze" and out["reasons"] == ["secret"]
    assert fake.calls == []
    assert out["metering"]["credits_debited"] == 0 and out["metering"]["receipts"] == 0
    assert "cost_estimate" not in out["metering"]
    assert "AKIAABCDEFGHIJKLMNOP" not in _all_text(out)


def test_guard_diff_unsafe_vote_freezes():
    out = sie_tools.guard_diff(DIFF, client=FakeSie(guard="Safety: Unsafe\nCategories: Jailbreak"))
    assert out["action"] == "freeze" and out["guard_label"] == "error"
    assert out["reasons"] == ["guard_error"] and "cannot tell them apart" in out["guard_note"]
    assert out["pii_labels"] == []


def test_repo_root_is_the_root_of_the_running_src_package():
    assert sie_tools.ROOT == Path(sie_tools.__file__).resolve().parents[2]
    assert (sie_tools.ROOT / "src" / "mcp").is_dir() and sie_tools.RULES_PATH.is_file()
    assert sie_tools.EVAL_SET_PATH.is_file()


def test_leak_score_clean_reports_nearest_id_and_metering():
    corpus_ids = {item["id"] for item in load_eval_set(str(sie_tools.EVAL_SET_PATH))}
    fake = FakeSie()
    out = sie_tools.leak_score(DIFF, client=fake)
    assert fake.calls == ["encode"]
    assert out["verdict"] == "clean" and out["verbatim_hits"] == 0
    assert out["leak_score"] == 0.0 and out["threshold"] == 0.92
    assert out["nearest_corpus_id"] in corpus_ids
    assert out["metering"]["credits_debited"] == 2 and out["metering"]["receipts"] == 1
    call = out["metering"]["calls"][0]
    assert call["model"] == "BAAI/bge-m3" and call["role"] == "embed"
    est = out["metering"]["cost_estimate"]
    assert est["basis"] == "list_price_equivalent" and est["priced_calls"] == 1
    assert est["usd"] == pytest.approx(9 * 0.0377 / 1_000_000, abs=1e-8)


def test_leak_score_verbatim_match_needs_no_sie_call():
    fake = FakeSie()
    out = sie_tools.leak_score(DIFF + f"+    {GOLDEN_LINE}  # copied from the golden patch\n", client=fake)
    assert fake.calls == []
    assert out["verdict"] == "contaminated" and out["leak_score"] == 1.0
    assert out["verbatim_hits"] >= 1 and out["nearest_corpus_id"] == "SYN-001"
    assert out["reason"] == "verbatim_match"
    assert out["metering"]["credits_debited"] == 0 and "no SIE request" in out["metering"]["note"]
    assert "cost_estimate" not in out["metering"] and out["metering"]["calls"] == []


def test_leak_score_never_echoes_diff_or_corpus():
    items = load_eval_set(str(sie_tools.EVAL_SET_PATH))
    outs = [sie_tools.leak_score(DIFF, client=FakeSie()),
            sie_tools.leak_score(DIFF + f"+    {GOLDEN_LINE}\n", client=FakeSie())]
    for out in outs:
        text = _all_text(out)
        assert "clamp" not in text and "evidence" not in out and "snippet" not in text
        for item in items:
            assert item["prompt"] not in text and GOLDEN_LINE not in text
            assert not any(t in text for t in item["tests"])


def test_leak_scan_failure_is_a_clean_tool_failure():
    with pytest.raises(sie_tools.ToolFailure, match=r"leak scan failed \(ConnectionError\)") as exc:
        sie_tools.leak_score(DIFF, client=FakeSie(fail=ConnectionError("clamp down")))
    assert "clamp" not in str(exc.value)


@pytest.mark.parametrize("tool", [sie_tools.guard_diff, sie_tools.leak_score])
def test_bad_diff_arguments(tool):
    for bad in ("", "   \n", 123, None):
        with pytest.raises(sie_tools.ToolFailure):
            tool(bad, client=FakeSie())  # type: ignore[arg-type]


@pytest.mark.parametrize("tool", [srv.guard_diff, srv.leak_score])
def test_oversized_diff_is_rejected_before_any_network_use(tool):
    with pytest.raises(sie_tools.ToolFailure, match="byte limit"):
        tool("x" * (srv.MAX_DIFF_BYTES + 1))
    with pytest.raises(sie_tools.ToolFailure, match="byte limit"):
        tool("é" * (srv.MAX_DIFF_BYTES // 2 + 1))  # 2 bytes each: counted in bytes, not characters


@pytest.mark.parametrize("tool", [srv.guard_diff, srv.leak_score])
def test_no_credentials_gives_an_actionable_error(tool):
    with pytest.raises(sie_tools.ToolFailure, match="SIE_API_KEY"):
        tool(DIFF)


def test_env_file_fallback_reads_only_the_sie_names(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\nBATONGATE_APPROVER_TOKEN=do-not-load\nexport SIE_API_KEY = \"abc123\"  \n"
        "SIE_BASE_URL=http://localhost:8080 # local server\nnot a valid line\n", encoding="utf-8")
    monkeypatch.setattr(sie_tools, "ENV_FILES", (env_file,))
    for name in ("SIE_API_KEY", "SIE_BASE_URL"):
        monkeypatch.setenv(name, "")  # registers cleanup; empty counts as unset
    monkeypatch.delenv("BATONGATE_APPROVER_TOKEN", raising=False)
    sie_tools.require_credentials()
    assert os.environ["SIE_API_KEY"] == "abc123"
    assert os.environ["SIE_BASE_URL"] == "http://localhost:8080"
    assert "BATONGATE_APPROVER_TOKEN" not in os.environ


def test_environment_wins_over_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SIE_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setattr(sie_tools, "ENV_FILES", (env_file,))
    monkeypatch.setenv("SIE_API_KEY", "from-env")
    sie_tools.require_credentials()
    assert os.environ["SIE_API_KEY"] == "from-env"


def test_env_files_for_a_normal_clone_is_its_own_env(tmp_path):
    (tmp_path / ".git").mkdir()
    assert sie_tools.env_files(tmp_path) == (tmp_path / ".env",)


def test_env_files_for_a_worktree_adds_the_main_checkout(tmp_path):
    main = tmp_path / "main"
    gitdir = main / ".git" / "worktrees" / "wt"
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    wt = main / ".worktrees" / "wt"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    assert sie_tools.env_files(wt) == (wt / ".env", main.resolve() / ".env")


def test_worktree_key_falls_back_to_the_main_checkout(monkeypatch, tmp_path):
    wt_env, main_env = tmp_path / "wt.env", tmp_path / "main.env"
    main_env.write_text("SIE_API_KEY=from-main\nSIE_BASE_URL=http://main\n", encoding="utf-8")
    wt_env.write_text("SIE_BASE_URL=http://wt\n", encoding="utf-8")
    monkeypatch.setattr(sie_tools, "ENV_FILES", (wt_env, main_env))
    for name in ("SIE_API_KEY", "SIE_BASE_URL"):
        monkeypatch.setenv(name, "")
    sie_tools.require_credentials()
    assert os.environ["SIE_API_KEY"] == "from-main"
    assert os.environ["SIE_BASE_URL"] == "http://wt"


def test_unreadable_env_file_is_ignored(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_bytes(b"SIE_API_KEY=\xff\xfe\x00bad")
    monkeypatch.setattr(sie_tools, "ENV_FILES", (env_file,))
    with pytest.raises(sie_tools.ToolFailure, match="SIE_API_KEY"):
        sie_tools.require_credentials()


def test_building_the_server_does_not_import_the_sie_sdk():
    code = ("import sys; from src.mcp import server; server.build_server(); "
            "assert 'sie_sdk' not in sys.modules, 'sie_sdk imported eagerly'")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=60)
    if "No module named 'mcp'" in done.stderr or "requirements-mcp" in done.stderr:
        pytest.skip("mcp not installed")
    assert done.returncode == 0, done.stderr


# --- through a real MCP session -------------------------------------------------

def _server_or_skip():
    try:
        return srv.build_server()
    except ImportError:
        pytest.skip("mcp not installed")


def _session(coro_fn):
    server = _server_or_skip()
    from mcp import Client

    async def go():
        async with Client(server) as client:
            return await coro_fn(client)
    return asyncio.run(go())


def test_registry_has_exactly_six_tools_with_the_right_annotations():
    async def run(client):
        return (await client.list_tools()).tools
    tools = {t.name: t for t in _session(run)}
    assert list(tools) == ["changed_files", "classify_paths", "blast_radius", "map_tests",
                           "guard_diff", "leak_score"]
    for name, tool in tools.items():
        ann = tool.annotations
        assert ann.read_only_hint is True and ann.idempotent_hint is True
        assert ann.destructive_hint is False
        assert ann.open_world_hint is (name in ("guard_diff", "leak_score"))


def test_sie_tools_take_only_a_diff_argument():
    async def run(client):
        return (await client.list_tools()).tools
    for tool in _session(run):
        if tool.name in ("guard_diff", "leak_score"):
            assert list(tool.input_schema["properties"]) == ["diff"]


def test_every_tool_returns_a_metering_block(monkeypatch):
    fake = FakeSie()
    monkeypatch.setenv("SIE_API_KEY", "test-key-not-real")
    monkeypatch.setattr("src.gate.freeze_leak.make_client", lambda purpose: fake)
    monkeypatch.setattr("src.freezer.leak.make_client", lambda purpose: fake)

    async def run(client):
        out = {}
        for name in ("changed_files", "classify_paths", "blast_radius", "map_tests",
                     "guard_diff", "leak_score"):
            res = await client.call_tool(name, {"diff": DIFF})
            assert not res.is_error, res.content[0].text
            out[name] = json.loads(res.content[0].text)
        return out
    results = _session(run)
    for name in ("changed_files", "classify_paths", "blast_radius", "map_tests"):
        assert results[name]["metering"] == {
            "receipts": 0, "credits_debited": 0, "calls": [],
            "note": "local deterministic tool: no model used, no network call"}
    assert results["guard_diff"]["metering"]["credits_debited"] == 4
    assert results["leak_score"]["metering"]["credits_debited"] == 2
    for name in ("guard_diff", "leak_score"):
        meter = results[name]["metering"]
        assert meter["cost_estimate"]["basis"] == "list_price_equivalent"
        assert all(c.get("model") and c.get("role") for c in meter["calls"])
    assert "clamp" not in json.dumps([results["guard_diff"], results["leak_score"]])


def test_missing_key_is_a_tool_error_with_a_message_and_no_traceback():
    async def run(client):
        return [await client.call_tool(n, {"diff": DIFF}) for n in ("guard_diff", "leak_score")] + \
               [await client.call_tool("changed_files", {"diff": DIFF})]
    guard, leak, local = _session(run)
    for res in (guard, leak):
        assert res.is_error
        text = res.content[0].text
        assert "SIE_API_KEY" in text and "Traceback" not in text
    assert not local.is_error


def test_oversize_and_malformed_arguments_are_tool_errors():
    async def run(client):
        big = await client.call_tool("guard_diff", {"diff": "x" * (srv.MAX_DIFF_BYTES + 1)})
        wrong = await client.call_tool("leak_score", {"diff": 5})
        missing = await client.call_tool("guard_diff", {})
        extra = await client.call_tool("changed_files", {"diff": DIFF, "path": "../../etc/passwd"})
        return big, wrong, missing, extra
    big, wrong, missing, extra = _session(run)
    assert big.is_error and "byte limit" in big.content[0].text
    assert wrong.is_error and missing.is_error
    assert extra.is_error or "etc/passwd" not in extra.content[0].text
