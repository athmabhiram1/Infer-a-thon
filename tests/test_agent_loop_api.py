"""Wiring tests: the triage sidecar annotates and can never change the gate decision."""
import copy
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import src.api.main as api  # noqa: E402
import src.ledger.worm as worm  # noqa: E402
from src.agent import triage  # noqa: E402

DIFFS = Path(ROOT) / "demo" / "diffs"
SAFE = lambda _d: {"guard_label": "safe", "redacted_text": "", "reasons": [], "metering": []}  # noqa: E731
UNSAFE = lambda _d: {"guard_label": "unsafe", "redacted_text": "", "reasons": [], "metering": []}  # noqa: E731
SMALL_DIFF = ("diff --git a/pkg/util.py b/pkg/util.py\n--- a/pkg/util.py\n+++ b/pkg/util.py\n"
              "@@ -1,2 +1,3 @@\n def h(x):\n+    y = x\n     return x\n")
SECRET_DIFF = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1,2 @@\n x = 1\n"
               "+KEY = 'AKIAIOSFODNN7EXAMPLE'\n")
PRESERVED = ("verdict", "why", "tests_to_run", "owner_to_tag", "evidence_id", "served_by",
             "cost_usd", "metering", "remediation", "summary", "advisory")


@pytest.fixture(autouse=True)
def _clear():
    triage.clear_cache()
    yield


def _verdict(diff, agent_fn=None, guard=SAFE):
    return api.build_verdict(diff, 20, guard_fn=guard, remediate_fn=None, agent_fn=agent_fn)


def _decision(result):
    return {k: copy.deepcopy(result.get(k)) for k in PRESERVED}


def _fixed(verdict):
    block = {"model": "m", "trace": [], "agent_proposed": verdict, "python_computed": "x",
             "agreement": False, "citations": [], "latency_ms": 1}
    return lambda _diff, _color, _ctx: block


@pytest.mark.parametrize("diff,guard", [(SMALL_DIFF, SAFE), (SMALL_DIFF, UNSAFE), (SECRET_DIFF, SAFE)])
@pytest.mark.parametrize("proposal", ["GREEN", "YELLOW", "RED"])
def test_agent_cannot_change_decision(diff, guard, proposal):
    base = _verdict(diff, guard=guard)
    with_agent = _verdict(diff, agent_fn=_fixed(proposal), guard=guard)
    assert _decision(with_agent) == _decision(base)
    assert with_agent["agent_loop"]["agent_proposed"] == proposal
    assert base["agent_loop"] is None


def test_red_not_upgraded_and_green_not_downgraded():
    red = _verdict(SECRET_DIFF, agent_fn=_fixed("GREEN"))
    assert red["verdict"] == "RED"
    green_base = _verdict(SMALL_DIFF)
    green = _verdict(SMALL_DIFF, agent_fn=_fixed("RED"))
    assert green["verdict"] == green_base["verdict"]


def test_agent_fn_receives_final_verdict_and_cannot_mutate_via_ctx():
    seen = {}

    def spy(diff, color, ctx):
        seen["color"] = color
        ctx["sie_results"]["guard_label"] = "safe"  # mutate the copy
        return {"skipped": "spy"}
    res = _verdict(SMALL_DIFF, agent_fn=spy, guard=UNSAFE)
    assert seen["color"] == res["verdict"] == _verdict(SMALL_DIFF, guard=UNSAFE)["verdict"]


def test_agent_exception_becomes_skipped_and_stage_recorded():
    def boom(*_a):
        raise RuntimeError("kaboom")
    res = _verdict(SMALL_DIFF, agent_fn=boom)
    assert res["agent_loop"] == {"skipped": "RuntimeError"}
    stage = [s for s in res["stages"] if s["name"] == "agent_loop"]
    assert len(stage) == 1 and stage[0]["status"] == "skipped"
    assert res["verdict"] == _verdict(SMALL_DIFF)["verdict"]


def test_non_dict_agent_result_is_skipped():
    res = _verdict(SMALL_DIFF, agent_fn=lambda *_a: "GREEN")
    assert res["agent_loop"] == {"skipped": "invalid_result"}


def test_no_agent_fn_means_no_stage_and_no_field():
    res = _verdict(SMALL_DIFF)
    assert res["agent_loop"] is None
    assert "agent_loop" not in [s["name"] for s in res["stages"]]


def test_env_flag(monkeypatch):
    monkeypatch.delenv("BATONGATE_AGENT_LOOP", raising=False)
    assert api.agent_loop_enabled() is True  # default on
    for off in ("0", "off", "OFF", "false", " no "):
        monkeypatch.setenv("BATONGATE_AGENT_LOOP", off)
        assert api.agent_loop_enabled() is False
        assert api.sie_agent_triage(SMALL_DIFF, "GREEN", {}) == {"skipped": "disabled"}
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")
    assert api.agent_loop_enabled() is True


def test_sie_agent_triage_never_raises(monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")
    import src.agent.triage as t
    monkeypatch.setattr(t, "run_triage", lambda *_a, **_k: (_ for _ in ()).throw(ValueError("x")))
    assert api.sie_agent_triage(SMALL_DIFF, "GREEN", {}) == {"skipped": "ValueError"}


# --- routes / ledger -------------------------------------------------------

@pytest.fixture
def gate_env(monkeypatch, tmp_path):
    from src.api.readiness import write_prewarm_receipt
    entries = []
    real = worm.append

    def capture(_path, entry):
        entries.append(copy.deepcopy(entry))
        return real(str(tmp_path / "audit.jsonl"), entry)
    monkeypatch.setattr(worm, "append", capture)
    monkeypatch.setattr(api, "sie_guard", SAFE)
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "clean", "metering": []})
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)
    return entries


def _post(diff):
    r = TestClient(api.app).post("/gate", json={"diff": diff})
    return r.status_code, r.json()


def test_gate_route_off_matches_and_ledger_identical(gate_env, monkeypatch):
    entries = gate_env
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "off")
    code_off, off = _post(SMALL_DIFF)
    assert off["agent_loop"] == {"skipped": "disabled"}

    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")
    fake = triage_fake()([tool_call("guard_vote"), tool_call("changed_files"), submit("RED")])
    monkeypatch.setattr("src.gate.sie_client.make_client", lambda *_a, **_k: fake)
    code_on, on = _post(SMALL_DIFF)
    assert code_on == code_off
    assert on["agent_loop"]["agent_proposed"] == "RED"
    for k in ("verdict", "why", "tests_to_run", "owner_to_tag", "evidence_id"):
        assert on[k] == off[k]
    assert len(entries) == 2
    strip = lambda e: {k: v for k, v in e.items() if k not in ("latency_ms", "ts", "seq", "prev", "hash")}  # noqa: E731
    assert "agent_loop" not in json.dumps(entries[1])
    assert set(entries[0]) == set(entries[1])
    assert strip(entries[0]).keys() == strip(entries[1]).keys()
    assert entries[0]["evidence_id"] == entries[1]["evidence_id"]
    assert [s["name"] for s in on["stages"]][-1] == "agent_loop"


def test_gate_route_red_stays_red_when_agent_says_green(gate_env, monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")
    fake = triage_fake()([tool_call("guard_vote"), tool_call("changed_files"), submit("GREEN")])
    monkeypatch.setattr("src.gate.sie_client.make_client", lambda *_a, **_k: fake)
    _, body = _post(SECRET_DIFF)
    assert body["verdict"] == "RED"
    assert body["agent_loop"]["agent_proposed"] == "GREEN"
    assert body["agent_loop"]["python_computed"] == "RED"
    assert body["agent_loop"]["agreement"] is False


def test_gate_route_two_parallel_calls_in_one_turn(gate_env, monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")
    fake = triage_fake()([multi_call(("guard_vote", {}), ("changed_files", {})), submit("RED")])
    monkeypatch.setattr("src.gate.sie_client.make_client", lambda *_a, **_k: fake)
    code, body = _post(SMALL_DIFF)
    assert code == 200 and "skipped" not in body["agent_loop"]
    assert [s["tool"] for s in body["agent_loop"]["trace"]] == [
        "guard_vote", "changed_files", "submit_verdict"]
    assert len(fake.calls) == 2 and all("parallel_tool_calls" not in c for c in fake.calls)


def test_gate_route_client_failure_is_skipped_not_error(gate_env, monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "on")

    def nope(*_a, **_k):
        raise RuntimeError("no sdk")
    monkeypatch.setattr("src.gate.sie_client.make_client", nope)
    code, body = _post(SMALL_DIFF)
    assert code == 200 and body["agent_loop"]["skipped"].startswith("client_unavailable")


def test_ledger_row_shape_unchanged(gate_env, monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "off")
    _post(SMALL_DIFF)
    assert set(gate_env[0]) == {"action", "verdict", "evidence_id", "input_sha256", "served_by",
                                "cost_usd", "metering", "latency_ms", "why"}


# --- helpers (kept at bottom: reuse the fake client from the triage tests) ---

def triage_fake():
    from tests.test_agent_triage import FakeClient
    return FakeClient


def tool_call(*a, **k):
    from tests.test_agent_triage import tool_call as tc
    return tc(*a, **k)


def multi_call(*a):
    from tests.test_agent_triage import multi_call as mc
    return mc(*a)


def submit(v):
    from tests.test_agent_triage import submit as s
    return s(v)
