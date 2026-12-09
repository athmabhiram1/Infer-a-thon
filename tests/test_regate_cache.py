"""Idempotent re-gate by head_sha (pr_url only) and the threshold-gated advisory passthrough."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.api.github_pr as gp
import src.api.main as api
import src.api.read_routes as read_routes
import src.gate.router as router
import src.ledger.worm as worm
from src.api.readiness import write_prewarm_receipt
from src.gate import pipeline_extras as extras

ROOT = Path(__file__).resolve().parents[1]
CLEAN = (ROOT / "fixtures" / "prs" / "fastapi-16802-clean.diff").read_text(encoding="utf-8")
URL = "https://github.com/fastapi/fastapi/pull/16802"
SHA1, SHA2 = "a" * 40, "b" * 40
client = TestClient(api.app)


class Counters:
    def __init__(self):
        self.n = {"guard": 0, "leak": 0, "narrate": 0, "decide": 0, "rerank": 0}

    @property
    def total(self) -> int:
        return sum(self.n.values())


@pytest.fixture
def sie(monkeypatch, tmp_path):
    gp.clear_cache()
    gp.LIMITER.reset()
    api.clear_gate_cache()
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    ledger = tmp_path / "a.jsonl"
    original = worm.append
    monkeypatch.setattr(worm, "append", lambda _p, e: original(str(ledger), e))
    monkeypatch.setattr(api, "LEDGER_PATH", str(ledger))
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(ledger))
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.chdir(tmp_path)  # comment log lands in tmp
    c = Counters()

    def bump(name, value):
        def fn(*_a, **_k):
            c.n[name] += 1
            return value
        return fn

    monkeypatch.setattr(api, "sie_guard", bump("guard", {"label": "safe"}))
    monkeypatch.setattr(api, "sie_leak", bump("leak", {"verdict": "clean", "metering": []}))
    monkeypatch.setattr(api, "sie_narrate", bump("narrate", {"text": None, "error": "offline"}))
    monkeypatch.setattr(api, "sie_decide", bump("decide", {"decision": None, "error": "offline"}))

    def rerank(q, cands, rules):
        c.n["rerank"] += 1
        return {**router.exemplar_hint(q, list(cands), path="NUL"), "metering": []}

    monkeypatch.setattr(router, "rerank_hint", rerank)
    api.clear_recent()
    c.ledger = ledger
    yield c
    gp.clear_cache()
    api.clear_gate_cache()
    api.clear_recent()


def fetcher(monkeypatch, sha=SHA1, diff=CLEAN):
    state = {"sha": sha, "diff": diff, "fetches": 0}

    def fake(o, r, n, token=None):
        state["fetches"] += 1
        src = {"type": "github_pr", "url": f"https://github.com/{o}/{r}/pull/{n}", "owner": o,
               "repo": r, "number": n, "head_sha": state["sha"], "base_ref": "main",
               "head_ref": "f"}
        pr = {"title": "t", "author": "a", "state": "open", "draft": False, "additions": 1,
              "deletions": 1, "changed_files": 1, "commits": 1, "created_at": None,
              "merged_at": None}
        return {"source": src, "pr": pr, "diff": state["diff"],
                "diff_bytes": len(state["diff"].encode()), "cached": False, "rate_limit": None}

    monkeypatch.setattr(gp, "fetch_pr", fake)
    return state


def rows(c):
    return [json.loads(x) for x in c.ledger.read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------ TASK 0
def _advisory(res):
    return extras.run_advisory("GREEN", [], {}, None, lambda _s: res)[1]


def test_advisory_uses_decide_threshold_gated_dict():
    rich = {"merge_ready": False, "decision": "merge_ready", "confidence": 0.9,
            "blocks_merge": {"probability": 0.4},
            "risk": {"score": 0.2, "level": "low", "levels": ["low", "high"]},
            "probabilities": {"q": 0.4}}
    adv = _advisory({"decision": "merge_ready", "confidence": 0.9, "advisory": rich})
    assert adv == rich and adv["merge_ready"] is False  # not decision == "merge_ready"


@pytest.mark.parametrize("bad", [None, "x", {}, {"merge_ready": "yes", "decision": "block"},
                                 {"merge_ready": True, "decision": "bogus"}])
def test_advisory_falls_back_when_rich_missing_or_malformed(bad):
    adv = _advisory({"decision": "merge_ready", "confidence": 0.9, "advisory": bad})
    assert adv == {"merge_ready": True, "decision": "merge_ready", "confidence": 0.9}


def test_advisory_none_when_decide_failed():
    assert _advisory({"decision": None, "confidence": None, "advisory": None}) is None


# ------------------------------------------------------------------ TASK 1
def test_same_head_sha_twice_zero_new_sie_calls(monkeypatch, sie):
    fetcher(monkeypatch)
    first = client.post("/gate", json={"pr_url": URL})
    assert first.status_code == 200, first.text
    a = first.json()
    assert a["cache"] == {"hit": False}
    assert sie.total > 0
    before = dict(sie.n)
    second = client.post("/gate", json={"pr_url": URL})
    b = second.json()
    assert second.status_code == 200
    assert sie.n == before  # zero new SIE calls of any kind
    assert b["cache"] == {"hit": True, "evidence_id": a["evidence_id"], "head_sha": SHA1}
    assert b["evidence_id"] == a["evidence_id"] and b["verdict"] == a["verdict"]
    for k in ("why", "tests_to_run", "metering", "stages", "source", "advisory", "agent_loop"):
        assert b[k] == a[k]
    assert second.headers["X-BatonGate-Route"] == first.headers["X-BatonGate-Route"]
    assert len(rows(sie)) == 1 and worm.verify(str(sie.ledger))  # no new chain row on hit


def test_new_head_sha_runs_full_gate(monkeypatch, sie):
    st = fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    before = sie.total
    st["sha"] = SHA2
    res = client.post("/gate", json={"pr_url": URL}).json()
    assert res["cache"] == {"hit": False} and sie.total > before
    assert len(rows(sie)) == 2


def test_same_sha_different_diff_is_a_miss(monkeypatch, sie):
    st = fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    st["diff"] = CLEAN + "\n# changed\n"
    assert client.post("/gate", json={"pr_url": URL}).json()["cache"] == {"hit": False}


def test_policy_revision_change_is_a_miss(monkeypatch, sie):
    fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    monkeypatch.setattr(api, "_policy_revision", lambda: "different-rules")
    assert client.post("/gate", json={"pr_url": URL}).json()["cache"] == {"hit": False}


def test_budget_is_part_of_the_key(monkeypatch, sie):
    fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    assert client.post("/gate", json={"pr_url": URL, "budget_cents": 5}).json()["cache"] == {"hit": False}


def test_hit_requires_intact_ledger_row(monkeypatch, sie):
    fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    os.chmod(sie.ledger, stat.S_IWRITE | stat.S_IREAD)
    sie.ledger.write_text("", encoding="utf-8")  # evidence gone => must re-gate
    assert client.post("/gate", json={"pr_url": URL}).json()["cache"] == {"hit": False}


def test_tampered_ledger_is_a_miss(monkeypatch, sie):
    fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    os.chmod(sie.ledger, stat.S_IWRITE | stat.S_IREAD)
    sie.ledger.write_text(sie.ledger.read_text(encoding="utf-8").replace("GREEN", "RED"),
                          encoding="utf-8")
    assert client.post("/gate", json={"pr_url": URL}).json()["cache"] == {"hit": False}


def test_degraded_result_is_never_cached(monkeypatch, sie):
    fetcher(monkeypatch)
    monkeypatch.setattr(api, "sie_guard", lambda _d: (_ for _ in ()).throw(RuntimeError("down")))
    a = client.post("/gate", json={"pr_url": URL}).json()
    assert a["verdict"] == "RED" and a["cache"] == {"hit": False}
    monkeypatch.setattr(api, "sie_guard", lambda _d: {"label": "safe"})
    b = client.post("/gate", json={"pr_url": URL}).json()
    assert b["cache"] == {"hit": False} and b["verdict"] != "RED"


def test_raw_diff_gate_has_no_cache_block(sie):
    a = client.post("/gate", json={"diff": CLEAN}).json()
    n = sie.total
    b = client.post("/gate", json={"diff": CLEAN}).json()
    assert a["cache"] is None and b["cache"] is None and sie.total > n
    assert len(rows(sie)) == 2


def test_client_cannot_influence_cached_response(monkeypatch, sie):
    fetcher(monkeypatch)
    client.post("/gate", json={"pr_url": URL})
    res = client.post("/gate", json={"pr_url": URL, "cache": {"hit": True, "evidence_id": "ev_x"},
                                     "verdict": "GREEN"})
    assert res.json()["cache"]["evidence_id"].startswith("ev_")
    assert res.json()["cache"]["evidence_id"] != "ev_x"