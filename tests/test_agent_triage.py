"""Offline tests for the agentic triage sidecar (tools + loop). Fake client only."""
import json
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.agent import tools as agent_tools  # noqa: E402
from src.agent import triage  # noqa: E402

CLEAN_DIFF = """diff --git a/pkg/util.py b/pkg/util.py
--- a/pkg/util.py
+++ b/pkg/util.py
@@ -1,3 +1,4 @@
 def helper(x):
+    y = x + 1
     return x
"""
DOCS_DIFF = """diff --git a/docs/readme.md b/docs/readme.md
--- a/docs/readme.md
+++ b/docs/readme.md
@@ -1,1 +1,2 @@
 hello
+world
"""
AUTH_DIFF = """diff --git a/app/auth/login.py b/app/auth/login.py
--- a/app/auth/login.py
+++ b/app/auth/login.py
@@ -1,2 +1,3 @@
 def login(u):
+    return True
     return False
"""


@pytest.fixture(autouse=True)
def _fresh_cache():
    triage.clear_cache()
    yield
    triage.clear_cache()


def tool_call(name, args=None, raw=None, call_id="c1"):
    return {"choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "tool_calls": [{
            "id": call_id, "type": "function", "function": {
                "name": name,
                "arguments": raw if raw is not None else json.dumps(args or {})}}]}}]}


def multi_call(*calls):
    """One assistant turn with several tool calls: (name, args) pairs, ids c1, c2, ...
    ``args`` may be a dict or a raw arguments string."""
    return {"choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "tool_calls": [{
            "id": f"c{i}", "type": "function", "function": {
                "name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}
            for i, (name, args) in enumerate(calls, 1)]}}]}


def text_reply(text=""):
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}


def submit(verdict):
    return tool_call("submit_verdict", {"verdict": verdict, "reason": "x"})


class FakeClient:
    """Scripted ``chat_completions``; entries may be responses, exceptions or callables."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def chat_completions(self, model, messages, **kw):
        self.calls.append({"model": model, "messages": json.loads(json.dumps(messages)), **kw})
        if not self.script:
            raise AssertionError("unexpected extra chat call")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item() if callable(item) else item


CTX = {"sie_results": {"guard_label": "safe", "reasons": [], "redacted_text": CLEAN_DIFF},
       "eval_set": []}


# --- tools -----------------------------------------------------------------

def test_seven_tools_with_openai_schemas():
    schemas = agent_tools.tool_schemas()
    names = [s["function"]["name"] for s in schemas]
    assert names == ["changed_files", "classify_paths", "blast_radius", "check_pii",
                     "guard_vote", "find_duplicate", "map_tests"]
    for s in schemas:
        assert s["type"] == "function"
        assert len(s["function"]["description"]) > 40
        assert s["function"]["parameters"]["type"] == "object"


def test_tool_dispatch_wraps_existing_functions():
    ctx = {"diff": AUTH_DIFF, "sie_results": {"guard_label": "unsafe", "reasons": ["pii_redacted"],
                                              "redacted_text": "x"}, "eval_set": []}
    cf = agent_tools.run_tool("changed_files", {}, ctx)
    assert cf["count"] == 1 and cf["files"][0]["path"] == "app/auth/login.py"
    assert cf["files"][0]["added"] == 1
    assert agent_tools.run_tool("classify_paths", {}, ctx)["classes"] == {"app/auth/login.py": "auth"}
    assert agent_tools.run_tool("classify_paths", {"paths": ["docs/a.md"]}, ctx)["classes"] == {
        "docs/a.md": "docs"}
    br = agent_tools.run_tool("blast_radius", {}, ctx)
    assert "login" in br["changed_funcs"]
    assert agent_tools.run_tool("guard_vote", {}, ctx) == {"label": "unsafe"}
    assert agent_tools.run_tool("check_pii", {}, ctx)["pii_found"] is True
    assert agent_tools.run_tool("find_duplicate", {}, ctx)["verbatim_hits"] == 0
    mt = agent_tools.run_tool("map_tests", {}, ctx)
    assert mt["source_without_tests"] is True and mt["tests"]


def test_find_duplicate_detects_verbatim_test_string():
    test_str = "assert compute_total(cart) == 4242424242"
    diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1,2 @@\n a\n+"
            + test_str + "\n")
    ctx = {"diff": diff, "eval_set": [{"id": "e1", "tests": [test_str], "golden_patch": ""}]}
    out = agent_tools.run_tool("find_duplicate", {}, ctx)
    assert out["verbatim_hits"] == 1 and out["hits"][0]["eval_id"] == "e1"


def test_check_pii_never_returns_values():
    ctx = {"diff": "a@b.com", "sie_results": {"guard_label": "safe", "reasons": ["pii_redacted"],
                                              "redacted_text": "[REDACTED]"}}
    out = json.dumps(agent_tools.run_tool("check_pii", {}, ctx))
    assert "a@b.com" not in out and '"frozen": true' in out


def test_tool_arg_validation():
    with pytest.raises(agent_tools.ToolArgError):
        agent_tools.run_tool("changed_files", {"bogus": 1}, {"diff": CLEAN_DIFF})
    with pytest.raises(agent_tools.ToolArgError):
        agent_tools.run_tool("classify_paths", {"paths": "nope"}, {"diff": CLEAN_DIFF})
    with pytest.raises(agent_tools.ToolArgError):
        agent_tools.run_tool("rm_rf", {}, {"diff": CLEAN_DIFF})


# --- loop ------------------------------------------------------------------

def test_happy_path_two_tools_then_submit():
    client = FakeClient([tool_call("classify_paths"), tool_call("map_tests"), submit("YELLOW")])
    res = triage.run_triage(CLEAN_DIFF, "YELLOW", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["classify_paths", "map_tests", "submit_verdict"]
    assert [t["step"] for t in res["trace"]] == [1, 2, 3]
    assert res["agent_proposed"] == "YELLOW" and res["python_computed"] == "YELLOW"
    assert res["agreement"] is True
    assert res["model"] == "Qwen/Qwen3.5-4B"
    assert set(res) == {"model", "trace", "agent_proposed", "python_computed", "gate_verdict",
                        "recompute_matches_gate", "agreement", "reducer", "evidence_basis",
                        "citations", "latency_ms", "suppressed", "suppressed_reasons"}
    assert res["reducer"] == "independent" and res["gate_verdict"] == "YELLOW"
    assert res["recompute_matches_gate"] is True and res["suppressed"] is False
    assert res["evidence_basis"]
    assert all({"step", "tool", "args", "result_summary", "ms"} <= set(t) for t in res["trace"])
    assert res["citations"] and res["citations"][0].startswith("classify_paths:")
    first, second, third = client.calls
    assert first["tool_choice"] == "auto" and first["temperature"] == 0
    assert "parallel_tool_calls" not in first
    assert len(first["tools"]) == 8  # 7 tools + submit_verdict
    # tool observation fed back with tool_call_id
    assert second["messages"][-1]["role"] == "tool" and second["messages"][-1]["tool_call_id"] == "c1"
    # final step offers only submit_verdict; "auto", not the slow constrained "required" path
    assert [t["function"]["name"] for t in third["tools"]] == ["submit_verdict"]
    assert third["tool_choice"] == "auto"


def test_different_diffs_different_tool_order():
    c1 = FakeClient([tool_call("classify_paths"), tool_call("map_tests"), submit("GREEN")])
    c2 = FakeClient([tool_call("check_pii"), tool_call("find_duplicate"), submit("RED")])
    r1 = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=c1)
    r2 = triage.run_triage(DOCS_DIFF, "RED", CTX, client=c2)
    assert [t["tool"] for t in r1["trace"][:2]] != [t["tool"] for t in r2["trace"][:2]]


def test_two_call_cap_third_tool_request_is_skipped():
    client = FakeClient([tool_call("changed_files"), tool_call("classify_paths"),
                         tool_call("map_tests"), tool_call("map_tests")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert "skipped" in res
    assert len(client.calls) == 4  # 2 tools, final step + its single retry; no 3rd tool ran
    assert all(c["tool_choice"] == "auto" for c in client.calls[2:])


def test_model_may_stop_early_with_submit():
    client = FakeClient([tool_call("guard_vote"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["guard_vote", "submit_verdict"]
    assert len(client.calls) == 2


def test_text_stop_forces_submit_step():
    client = FakeClient([tool_call("guard_vote"), text_reply("done"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    assert client.calls[2]["tool_choice"] == "auto"


def test_first_step_falls_back_to_required():
    client = FakeClient([text_reply("thinking"), tool_call("changed_files"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    assert [c["tool_choice"] for c in client.calls[:2]] == ["auto", "required"]


def test_no_tool_call_even_when_required_is_skipped():
    client = FakeClient([text_reply("a")] * 4)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res == {"skipped": "no_tool_call"}


def test_final_json_text_verdict_accepted():
    client = FakeClient([tool_call("guard_vote"), tool_call("changed_files"),
                         text_reply('<think>x</think>{"verdict": "RED"}')])
    res = triage.run_triage(CLEAN_DIFF, "RED", CTX, client=client)
    assert res["agent_proposed"] == "RED"


def test_timeout_is_skipped(monkeypatch):
    monkeypatch.setattr(triage, "CALL_TIMEOUT_S", 0.05)
    client = FakeClient([lambda: time.sleep(0.5) or submit("GREEN")] * 2)
    t = time.monotonic()
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res == {"skipped": "call_timeout"}
    assert time.monotonic() - t < 0.4


def test_wall_clock_budget_is_skipped(monkeypatch):
    monkeypatch.setattr(triage, "WALL_TIMEOUT_S", 0.0)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient([submit("GREEN")]))
    assert res == {"skipped": "wall_timeout"}


def test_tool_timeout_is_skipped(monkeypatch):
    monkeypatch.setattr(triage, "CALL_TIMEOUT_S", 0.05)
    slow = agent_tools.AgentTool("guard_vote", "d" * 50, agent_tools._NO_ARGS,
                                 lambda a, c: time.sleep(0.5) or {})
    monkeypatch.setitem(agent_tools.TOOLS_BY_NAME, "guard_vote", slow)
    client = FakeClient([tool_call("guard_vote")] * 2)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["skipped"].startswith("tool_timeout")


def test_malformed_args_skipped_after_one_retry():
    client = FakeClient([tool_call("guard_vote", raw="{not json")] * 2)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["skipped"].startswith("malformed_tool_args")
    assert len(client.calls) == 2


def test_malformed_args_retry_can_recover():
    client = FakeClient([tool_call("guard_vote", raw="{not json"), tool_call("guard_vote"),
                         submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"


def test_schema_invalid_args_and_unknown_tool_skipped():
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient(
        [tool_call("changed_files", {"x": 1})] * 2))
    assert res["skipped"].startswith("bad_tool_args")
    triage.clear_cache()
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient(
        [tool_call("delete_everything")] * 2))
    assert res["skipped"].startswith("unknown_tool")


def test_invalid_verdict_value_skipped():
    client = FakeClient([submit("PURPLE")] * 2)
    assert triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client) == {"skipped": "bad_verdict"}


def test_llm_error_and_malformed_response_skipped():
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient(
        [RuntimeError("503 provisioning")] * 2))
    assert res["skipped"].startswith("llm_error")
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient([{"nope": 1}] * 2))
    assert res == {"skipped": "malformed_response"}


def test_parallel_tool_calls_never_sent():
    client = FakeClient([text_reply("thinking"), multi_call(("changed_files", {}),
                                                            ("guard_vote", {})), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    assert len(client.calls) == 3  # includes the first-step "required" fallback
    assert all("parallel_tool_calls" not in c for c in client.calls)


def test_provider_parallel_violation_error_is_clean_skip():
    err = RuntimeError("500 parallel_tool_calls_violated: model attempted a second tool call")
    client = FakeClient([err, err])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["skipped"].startswith("llm_error") and "parallel_tool_calls_violated" in res["skipped"]
    assert len(client.calls) == 2  # one retry, then skipped
    assert all("parallel_tool_calls" not in c for c in client.calls)


def test_two_calls_in_one_turn_both_run_and_both_answered():
    raw = '{"paths": [ "pkg/util.py" ]}'
    client = FakeClient([multi_call(("classify_paths", raw), ("map_tests", {})), submit("YELLOW")])
    res = triage.run_triage(CLEAN_DIFF, "YELLOW", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["classify_paths", "map_tests", "submit_verdict"]
    assert [t["step"] for t in res["trace"]] == [1, 2, 3]
    assert all(set(t) == {"step", "tool", "args", "result_summary", "observation_truncated", "ms"}
               for t in res["trace"])
    assert res["agent_proposed"] == "YELLOW" and res["python_computed"] == "YELLOW"
    assert res["agreement"] is True and "skipped" not in res
    assert len(client.calls) == 2
    msgs = client.calls[1]["messages"]
    assistant, tool_msgs = msgs[2], msgs[3:]
    assert msgs[1]["role"] == "user" and assistant["role"] == "assistant"
    assert [tc["id"] for tc in assistant["tool_calls"]] == ["c1", "c2"]
    assert assistant["tool_calls"][0]["function"]["arguments"] == raw  # sent back unchanged
    assert [m["role"] for m in tool_msgs] == ["tool", "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c1", "c2"]
    assert "pkg/util.py" in tool_msgs[0]["content"]
    assert client.calls[1]["tool_choice"] == "auto"  # budget spent: only submit offered
    assert [t["function"]["name"] for t in client.calls[1]["tools"]] == ["submit_verdict"]


def test_over_budget_turn_runs_up_to_budget_and_answers_the_rest():
    client = FakeClient([multi_call(("changed_files", {}), ("classify_paths", {}),
                                    ("map_tests", {})), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["changed_files", "classify_paths", "submit_verdict"]
    assert not any(c.startswith("map_tests") for c in res["citations"])
    tool_msgs = client.calls[1]["messages"][3:]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c1", "c2", "c3"]
    assert json.loads(tool_msgs[2]["content"]) == {"error": "tool budget exhausted"}
    assert "pkg/util.py" in tool_msgs[0]["content"]
    assert len(client.calls) == 2


def test_budget_is_total_across_turns():
    client = FakeClient([tool_call("changed_files", call_id="a1"),
                         multi_call(("classify_paths", {}), ("map_tests", {})), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    # map_tests would exceed the total of 2
    assert [t["tool"] for t in res["trace"]] == ["changed_files", "classify_paths", "submit_verdict"]
    assert [t["step"] for t in res["trace"]] == [1, 2, 3]
    last = client.calls[2]["messages"]
    assert [m["tool_call_id"] for m in last if m["role"] == "tool"] == ["a1", "c1", "c2"]
    assert json.loads(last[-1]["content"]) == {"error": "tool budget exhausted"}
    assert [t["function"]["name"] for t in client.calls[2]["tools"]] == ["submit_verdict"]


@pytest.mark.parametrize("order", ["submit_last", "submit_first"])
def test_submit_with_other_calls_runs_reads_first_then_accepts(order):
    calls = [("classify_paths", {}), ("submit_verdict", {"verdict": "GREEN", "reason": "x"})]
    client = FakeClient([multi_call(*(calls if order == "submit_last" else calls[::-1]))])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["classify_paths", "submit_verdict"]
    assert res["agent_proposed"] == "GREEN" and res["python_computed"] == "YELLOW"
    assert len(client.calls) == 1  # accepted without another model turn


def test_submit_with_over_budget_reads_runs_only_budget():
    client = FakeClient([multi_call(("changed_files", {}), ("classify_paths", {}),
                                    ("map_tests", {}),
                                    ("submit_verdict", {"verdict": "YELLOW"}))])
    res = triage.run_triage(CLEAN_DIFF, "YELLOW", CTX, client=client)
    assert [t["tool"] for t in res["trace"]] == ["changed_files", "classify_paths", "submit_verdict"]
    assert res["agent_proposed"] == "YELLOW"


@pytest.mark.parametrize("bad", [{"verdict": "PURPLE"}, {}, {"verdict": None}])
def test_malformed_submit_in_mixed_turn_is_skip_and_runs_nothing(monkeypatch, bad):
    ran = []
    monkeypatch.setattr(agent_tools, "run_tool", lambda name, *_a: ran.append(name) or {})
    client = FakeClient([multi_call(("classify_paths", {}), ("submit_verdict", bad))] * 2)
    assert triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client) == {"skipped": "bad_verdict"}
    assert ran == []


def test_two_submits_in_one_turn_is_skip():
    two = multi_call(("submit_verdict", {"verdict": "GREEN"}), ("submit_verdict", {"verdict": "RED"}))
    client = FakeClient([two, two])
    assert triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client) == {"skipped": "multiple_submit"}


def test_invalid_call_in_multi_call_turn_runs_no_tool(monkeypatch):
    ran = []
    monkeypatch.setattr(agent_tools, "run_tool", lambda name, *_a: ran.append(name) or {})
    client = FakeClient([multi_call(("classify_paths", {}), ("delete_everything", {}))] * 2)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["skipped"].startswith("unknown_tool") and ran == []


def test_multi_call_turn_is_skip_when_second_tool_breaks(monkeypatch):
    def run_tool(name, args, ctx):
        if name == "map_tests":
            raise RuntimeError("boom")
        return {}
    monkeypatch.setattr(agent_tools, "run_tool", run_tool)
    client = FakeClient([multi_call(("classify_paths", {}), ("map_tests", {}))] * 2)
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res == {"skipped": "tool_error: map_tests: RuntimeError"}


def test_disagreement_flagged_python_verdict_stays():
    client = FakeClient([tool_call("classify_paths"), tool_call("blast_radius"), submit("GREEN")])
    res = triage.run_triage(AUTH_DIFF, "RED", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    # independent recompute: auth path touched, no credential-guard rule hit => YELLOW,
    # which differs from the gate's RED. The gate verdict is reported, not echoed.
    assert res["gate_verdict"] == "RED"
    assert res["python_computed"] == "YELLOW"
    assert res["recompute_matches_gate"] is False
    assert res["agreement"] is False
    assert any("classify_paths:auth" in b for b in res["evidence_basis"])
def test_unknown_python_verdict_fails_closed_to_red():
    client = FakeClient([tool_call("guard_vote"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "weird", CTX, client=client)
    assert res["gate_verdict"] == "RED"
    assert res["python_computed"] == "YELLOW" and res["recompute_matches_gate"] is False
    assert res["agreement"] is False


def test_cached_by_diff_hash_and_skips_not_cached():
    client = FakeClient([tool_call("guard_vote"), submit("GREEN")])
    first = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    again = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=FakeClient([]))
    assert again == first and len(client.calls) == 2
    bad = FakeClient([RuntimeError("x")] * 2)
    assert "skipped" in triage.run_triage(DOCS_DIFF, "GREEN", CTX, client=bad)
    ok = FakeClient([tool_call("guard_vote"), submit("GREEN")])
    assert "skipped" not in triage.run_triage(DOCS_DIFF, "GREEN", CTX, client=ok)


def test_never_raises():
    class Boom:
        def chat_completions(self, *a, **k):
            raise ValueError("boom")
    assert "skipped" in triage.run_triage(None, None, None, client=Boom())
    assert "skipped" in triage.run_triage(CLEAN_DIFF, "GREEN", {"sie_results": 5}, client=Boom())


def test_client_construction_failure_is_skipped(monkeypatch):
    import src.gate.sie_client as sc
    monkeypatch.setattr(sc, "make_client", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("no sdk")))
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX)
    assert res["skipped"].startswith("client_unavailable")


# --- path diversity (plan T1 a): planner keys off the summary --------------
PII_DIFF = """diff --git a/config/settings.yaml b/config/settings.yaml
--- a/config/settings.yaml
+++ b/config/settings.yaml
@@ -1,1 +1,2 @@
 name: app
+contact: jane.doe@example.com
"""
LOCK_DIFF = """diff --git a/poetry.lock b/poetry.lock
--- a/poetry.lock
+++ b/poetry.lock
@@ -1,1 +1,2 @@
 [[package]]
+name = "left-pad"
"""
PLANS = {"lock": ["changed_files", "guard_vote"], "pii": ["check_pii", "find_duplicate"],
         "auth": ["classify_paths", "blast_radius"], "src": ["classify_paths", "map_tests"]}


class SummaryKeyedClient:
    """Fake planner that reads the user summary text and picks tools from it."""
    def __init__(self):
        self.user_prompts = []
        self.n = 0

    def chat_completions(self, model, messages, **kw):
        user = messages[1]["content"]
        if not self.user_prompts:
            self.user_prompts.append(user)
        if "lockfile_present: yes" in user:
            plan = PLANS["lock"]
        elif "pii_signal: yes" in user:
            plan = PLANS["pii"]
        elif "[auth]" in user:
            plan = PLANS["auth"]
        else:
            plan = PLANS["src"]
        done = sum(1 for m in messages if m["role"] == "tool")
        return tool_call(plan[done]) if done < 2 else submit("GREEN")


def _run_keyed(diff, ctx=None):
    client = SummaryKeyedClient()
    res = triage.run_triage(diff, "GREEN", ctx or {"eval_set": [], "sie_results": {"guard_label": "safe", "reasons": [], "redacted_text": diff}}, client=client)
    return res, client.user_prompts[0]


def test_summary_drives_different_tool_orders_across_fixtures():
    pii_ctx = {"eval_set": [], "sie_results": {
        "guard_label": "safe", "reasons": ["pii_redacted"],
        "redacted_text": PII_DIFF.replace("jane.doe@example.com", "[EMAIL]")}}
    cases = {"clean": (CLEAN_DIFF, None), "pii": (PII_DIFF, pii_ctx),
             "auth": (AUTH_DIFF, None), "lock": (LOCK_DIFF, None)}
    orders = {}
    for name, (diff, ctx) in cases.items():
        res, _ = _run_keyed(diff, ctx)
        orders[name] = [t["tool"] for t in res["trace"][:2]]
    assert orders == {"clean": PLANS["src"], "pii": PLANS["pii"],
                      "auth": PLANS["auth"], "lock": PLANS["lock"]}
    assert len({tuple(o) for o in orders.values()}) == 4


def test_summary_contains_categories_counts_and_flags():
    ctx = {"diff": AUTH_DIFF + LOCK_DIFF, "eval_set": []}
    s = triage.build_summary(ctx)
    assert s["categories"] == {"auth": 1, "lockfile": 1}
    assert s["added"] == 2 and s["removed"] == 0
    assert s["lockfile_present"] is True and s["tests_changed"] is False
    assert s["pii_signal"] is False
    prompt = triage._user_prompt(ctx["diff"], dict(ctx))
    for needle in ("app/auth/login.py [auth]", "poetry.lock [lockfile]", "auth=1",
                   "lockfile=1", "Lines: +2/-0", "tests_changed: no", "lockfile_present: yes",
                   "pii_signal: no"):
        assert needle in prompt


def test_summary_pii_signal_and_no_raw_pii_in_prompt():
    redacted = PII_DIFF.replace("jane.doe@example.com", "[EMAIL]")
    ctx = {"diff": PII_DIFF, "eval_set": [], "sie_results": {
        "guard_label": "safe", "reasons": ["pii_redacted"], "redacted_text": redacted}}
    prompt = triage._user_prompt(PII_DIFF, dict(ctx))
    assert "pii_signal: yes" in prompt and "jane.doe@example.com" not in prompt
    assert "[EMAIL]" in prompt


def test_tool_descriptions_say_when_relevant():
    desc = {t.name: t.description for t in agent_tools.TOOLS}
    assert all("Relevant" in d for d in desc.values())
    assert "auth" in desc["blast_radius"] and "pii_signal" in desc["check_pii"]
    assert "lockfile" in desc["guard_vote"] and "tests_changed" in desc["map_tests"]


def test_trace_has_observation_truncated_and_keeps_old_keys():
    client = FakeClient([tool_call("changed_files"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    for step in res["trace"]:
        assert {"step", "tool", "args", "result_summary", "ms",
                "observation_truncated"} <= set(step)
        assert len(step["observation_truncated"]) <= 300
    assert "pkg/util.py" in res["trace"][0]["observation_truncated"]


def test_veto_evidence_recorded_in_citations_and_python_wins():
    ctx = {"eval_set": [], "sie_results": {
        "guard_label": "unsafe", "reasons": ["pii_redacted"], "redacted_text": "x"}}
    client = FakeClient([tool_call("check_pii"), tool_call("guard_vote"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "RED", ctx, client=client)
    assert res["python_computed"] == "RED" and res["agent_proposed"] == "GREEN"
    assert any(c.startswith("veto_evidence: check_pii") for c in res["citations"])
    assert "veto_evidence: guard_vote: unsafe" in res["citations"]
# --- independent reducer -----------------------------------------------------
SECRET_DIFF = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1,2 @@\n x = 1\n"
               "+KEY = 'AKIAIOSFODNN7EXAMPLE'\n")
def _run(diff, gate, ctx=None, plan=("guard_vote",), propose="GREEN"):
    triage.clear_cache()
    client = FakeClient([*[tool_call(t) for t in plan], submit(propose)])
    return triage.run_triage(diff, gate, ctx if ctx is not None else CTX, client=client)
@pytest.mark.parametrize("gate", ["GREEN", "YELLOW", "RED"])
def test_python_computed_does_not_depend_on_gate_verdict(gate):
    res = _run(CLEAN_DIFF, gate)
    assert res["python_computed"] == "YELLOW"  # source change, blast radius, no tests mapped
    assert res["gate_verdict"] == gate
    assert res["recompute_matches_gate"] is (gate == "YELLOW")
    assert res["reducer"] == "independent"
def test_reducer_red_on_secret_veto_even_if_gate_said_green():
    res = _run(SECRET_DIFF, "GREEN", propose="GREEN")
    assert res["python_computed"] == "RED" and res["gate_verdict"] == "GREEN"
    assert res["recompute_matches_gate"] is False and res["agreement"] is False
    assert any("deterministic_veto:secret" in b for b in res["evidence_basis"])
def test_reducer_red_on_guard_unsafe_and_pii_freeze():
    unsafe = {"eval_set": [], "sie_results": {"guard_label": "unsafe", "reasons": [], "redacted_text": ""}}
    res = _run(CLEAN_DIFF, "GREEN", unsafe)
    assert res["python_computed"] == "RED"
    assert any(b.startswith("python:guard_policy:guard:unsafe") for b in res["evidence_basis"])
    frozen = {"eval_set": [], "sie_results": {"guard_label": "safe", "reasons": ["pii_redacted"],
                                              "redacted_text": "[REDACTED]"}}
    res = _run(CLEAN_DIFF, "GREEN", frozen, plan=("check_pii",))
    assert res["python_computed"] == "RED"
    assert any(b == "agent_tool:check_pii:frozen" for b in res["evidence_basis"])
def test_reducer_red_on_verbatim_leak_and_auth_rule():
    test_str = "assert compute_total(cart) == 4242424242"
    diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1,2 @@\n a\n+"
            + test_str + "\n")
    ctx = {"eval_set": [{"id": "e1", "tests": [test_str], "golden_patch": ""}],
           "sie_results": {"guard_label": "safe", "reasons": [], "redacted_text": diff}}
    res = _run(diff, "GREEN", ctx)
    assert res["python_computed"] == "RED"
    assert any("find_duplicate:verbatim_hits=1" in b for b in res["evidence_basis"])
    auth = ("diff --git a/app/auth/login.py b/app/auth/login.py\n--- a/app/auth/login.py\n"
            "+++ b/app/auth/login.py\n@@ -1,2 +1,3 @@\n def login(u, password):\n"
            "+    ok = check(u, password)\n     return False\n")
    from src.guard.auth_rules import check_auth_guard
    if check_auth_guard(auth) is not None:  # rule fires => reducer must be RED
        assert _run(auth, "GREEN")["python_computed"] == "RED"
def test_reducer_green_when_no_evidence():
    res = _run(DOCS_DIFF, "RED", plan=("changed_files",))
    assert res["python_computed"] == "GREEN"
    assert res["evidence_basis"] == ["python:no_red_or_yellow_evidence"]
    assert res["recompute_matches_gate"] is False
def test_reducer_reuses_agent_observation_label():
    res = _run(CLEAN_DIFF, "YELLOW", plan=("classify_paths", "blast_radius"))
    assert any(b.startswith("agent_tool:") for b in res["evidence_basis"])
def test_echo_fallback_when_recompute_cannot_run(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("no checks")
    monkeypatch.setattr(triage, "recompute_verdict", boom)
    res = _run(CLEAN_DIFF, "RED", propose="RED")
    assert res["reducer"] == "echo_fallback" and res["reducer_reason"].startswith("RuntimeError")
    assert res["python_computed"] == res["gate_verdict"] == "RED"
    assert res["recompute_matches_gate"] is True and res["agreement"] is True
    assert res["evidence_basis"] == []


# --- latency: the forced ("required") call is the slow server path ----------------
def test_final_submit_turn_never_uses_required_in_normal_flow():
    client = FakeClient([tool_call("changed_files"), tool_call("classify_paths"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    assert [c["tool_choice"] for c in client.calls] == ["auto", "auto", "auto"]


def test_final_text_verdict_is_accepted_without_a_forced_call():
    client = FakeClient([tool_call("changed_files"), tool_call("classify_paths"),
                         text_reply('{"verdict": "YELLOW"}')])
    res = triage.run_triage(CLEAN_DIFF, "YELLOW", CTX, client=client)
    assert res["agent_proposed"] == "YELLOW"
    assert len(client.calls) == 3 and all(c["tool_choice"] == "auto" for c in client.calls)


def test_final_turn_escalates_to_required_only_when_auto_gave_nothing():
    client = FakeClient([tool_call("changed_files"), tool_call("classify_paths"),
                         text_reply("I think it is fine"), submit("GREEN")])
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res["agent_proposed"] == "GREEN"
    assert [c["tool_choice"] for c in client.calls] == ["auto", "auto", "auto", "required"]


def test_slow_required_call_cannot_hold_the_run_past_the_wall(monkeypatch):
    """Simulates the live 503/provisioning stall: required calls hang, retry must respect the wall."""
    monkeypatch.setattr(triage, "CALL_TIMEOUT_S", 0.2)
    monkeypatch.setattr(triage, "WALL_TIMEOUT_S", 0.5)

    class Slow(FakeClient):
        def chat_completions(self, model, messages, **kw):
            if kw.get("tool_choice") == "required":
                time.sleep(2)
            return super().chat_completions(model, messages, **kw)

    client = Slow([tool_call("changed_files"), tool_call("classify_paths"),
                   text_reply("no verdict"), text_reply("no verdict"), text_reply("x"), text_reply("x")])
    t = time.monotonic()
    res = triage.run_triage(CLEAN_DIFF, "GREEN", CTX, client=client)
    assert res == {"skipped": "call_timeout"} or res.get("skipped") == "wall_timeout"
    assert time.monotonic() - t < 0.9
