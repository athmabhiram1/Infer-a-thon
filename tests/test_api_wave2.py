"""Wave 2 API integration: leak scan, advisory lanes, remediation, recheck, CORS, UI.

All SIE-facing functions are injected stand-ins; nothing here touches the network.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.api.main as api
import src.ledger.worm as worm
from src.api.readiness import write_prewarm_receipt
from src.gate import pipeline_extras as extras

ROOT = Path(__file__).resolve().parents[1]
QUARANTINE_DIFF = "not python at all {{{"  # guard allows, AST unknown => YELLOW, no network
SAFE = {"guard_label": "safe"}
CLEAN = {"verdict": "clean", "metering": []}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    original_append = worm.append
    monkeypatch.setattr(worm, "append", lambda _p, entry: original_append(str(tmp_path / "a.jsonl"), entry))
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "sie_guard", lambda _d: {"label": "safe"})
    monkeypatch.setattr(api, "sie_leak", lambda _t: dict(CLEAN))
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    import src.agent.remediate as remediate_mod
    monkeypatch.setattr(remediate_mod, "remediate",
                        lambda *_a, **_k: {"status": "unavailable", "reason": "offline"})
    api.clear_recent()
    yield
    api.clear_recent()


def verdict(diff=QUARANTINE_DIFF, **kw):
    kw.setdefault("remediate_fn", None)
    return api.build_verdict(diff, sie_results=dict(SAFE), **kw)


# ---------------------------------------------------------------- leak scan

def test_leak_clean_does_not_change_verdict_and_merges_metering():
    call = {"served_by": "local", "usage": {"input_tokens": 5}, "credits_debited": 2}
    seen = []
    res = verdict(leak_fn=lambda t: seen.append(t) or {"verdict": "clean", "metering": [call]})
    assert res["verdict"] == "YELLOW" and seen == [QUARANTINE_DIFF]
    assert res["metering"]["calls"][0]["credits_debited"] == 2


def test_leak_contaminated_is_red_with_reason_code():
    res = verdict(leak_fn=lambda _t: {"verdict": "contaminated", "reason": "verbatim_match"})
    assert res["verdict"] == "RED" and "leak:contaminated" in res["why"]


@pytest.mark.parametrize("fn", [
    lambda _t: (_ for _ in ()).throw(RuntimeError("boom")),
    lambda _t: {"verdict": "contaminated", "reason": "leak_scan_error"},
    lambda _t: {"verdict": "???"},
    lambda _t: None,
])
def test_leak_error_or_malformed_is_red(fn):
    res = verdict(leak_fn=fn)
    assert res["verdict"] == "RED" and "leak:error" in res["why"]


def test_leak_scans_redacted_text_not_raw():
    seen = []
    api.build_verdict("raw Alice Smith", sie_results={"guard_label": "safe", "redacted_text": "raw [REDACTED]"},
                      remediate_fn=None, leak_fn=lambda t: seen.append(t) or dict(CLEAN))
    assert seen == ["raw [REDACTED]"]


def test_leak_skipped_on_deterministic_veto_and_on_guard_block():
    seen = []
    veto = api.build_verdict("token AKIAIOSFODNN7EXAMPLE", remediate_fn=None,
                             leak_fn=lambda t: seen.append(t) or dict(CLEAN))
    blocked = api.build_verdict(QUARANTINE_DIFF, sie_results={"guard_label": "unsafe"}, remediate_fn=None,
                                leak_fn=lambda t: seen.append(t) or dict(CLEAN))
    assert veto["verdict"] == "RED" and blocked["verdict"] == "RED" and seen == []


def test_leak_over_budget_metering_is_red():
    call = {"served_by": "local", "cost_usd": 5.0}
    res = verdict(leak_fn=lambda _t: {"verdict": "clean", "metering": [call]})
    assert res["verdict"] == "RED" and any("budget" in w for w in res["why"])


# ------------------------------------------------------------ advisory lanes

def test_advisory_success_adds_fields_without_changing_verdict():
    base = verdict()
    seen = []
    def narrate(v, reasons, ctx):
        seen.append((v, reasons, ctx))
        return {"text": "Needs review.", "metering": {"served_by": "local", "credits_debited": 1}}
    res = verdict(narrate_fn=narrate,
                  decide_fn=lambda _s: {"decision": "needs_review", "confidence": 0.8,
                                        "metering": {"served_by": "local", "credits_debited": 1}})
    assert res["verdict"] == base["verdict"] == "YELLOW"
    assert res["summary"] == "Needs review."
    assert res["advisory"] == {"merge_ready": False, "decision": "needs_review", "confidence": 0.8}
    assert len(res["metering"]["calls"]) == 2
    assert QUARANTINE_DIFF not in repr(seen)  # never the raw diff


@pytest.mark.parametrize("bad", [
    lambda *_a: (_ for _ in ()).throw(RuntimeError("x")),
    lambda *_a: None,
    lambda *_a: {"text": "x", "error": "failed"},
    lambda *_a: {"decision": "maybe", "confidence": 5},
])
def test_advisory_failures_are_none_and_verdict_unchanged(bad):
    res = verdict(narrate_fn=bad, decide_fn=bad)
    assert res["verdict"] == "YELLOW" and res["summary"] is None and res["advisory"] is None


def test_advisory_timeout_is_bounded(monkeypatch):
    monkeypatch.setattr(extras, "ADVISORY_TIMEOUT_S", 0.2)
    start = time.monotonic()
    res = verdict(narrate_fn=lambda *_a: time.sleep(3), decide_fn=lambda _s: time.sleep(3))
    assert time.monotonic() - start < 1.5
    assert res["verdict"] == "YELLOW" and res["summary"] is None and res["advisory"] is None


def test_advisory_never_downgrades_red():
    res = verdict(leak_fn=lambda _t: {"verdict": "contaminated", "reason": "x"},
                  narrate_fn=lambda *_a: {"text": "all good"},
                  decide_fn=lambda _s: {"decision": "merge_ready", "confidence": 0.99})
    assert res["verdict"] == "RED"


def test_decide_context_has_no_diff():
    seen = []
    verdict(decide_fn=lambda s: seen.append(s) or {})
    assert seen and QUARANTINE_DIFF not in json.dumps(seen)


# --------------------------------------------------------------- remediation

def _proposal(diff, **over):
    base = {"status": "verified", "patch_sha256": sha(diff), "test_file": "tests/test_new.py",
            "test_source": "SECRET_TEST_BODY",
            "pytest": {"exit_code": 0, "passed": 3, "failed": 0, "tail": "3 passed"}}
    base.update(over)
    return base


def test_yellow_returns_verified_proposal_but_stays_yellow():
    res = verdict(remediate_fn=lambda d, t, s, r: _proposal(QUARANTINE_DIFF))
    rem = res["remediation"]
    assert res["verdict"] == "YELLOW"
    assert rem["status"] == "verified" and rem["test_file"] == "tests/test_new.py"
    assert "test_source" not in rem and rem["proposal_id"].startswith("rp_")


@pytest.mark.parametrize("raw", [
    {"verdict": "GREEN", "test_path": "t.py", "pytest_rc": 0},
    _proposal(QUARANTINE_DIFF, patch_sha256="0" * 64),
    _proposal(QUARANTINE_DIFF, pytest={"exit_code": 1, "passed": 1, "failed": 1, "tail": ""}),
    "garbage",
])
def test_untrusted_proposals_are_downgraded(raw):
    res = verdict(remediate_fn=lambda d, t, s, r: raw)
    assert res["verdict"] == "YELLOW"
    assert res["remediation"]["status"] != "verified"
    assert res["remediation"]["proposal_id"] is None


def test_remediation_timeout_is_bounded(monkeypatch):
    monkeypatch.setattr(extras, "REMEDIATE_TIMEOUT_S", 0.2)
    start = time.monotonic()
    res = verdict(remediate_fn=lambda *_a: time.sleep(3))
    assert time.monotonic() - start < 1.5
    assert res["verdict"] == "YELLOW" and res["remediation"]["status"] == "unavailable"


def test_remediation_error_is_unavailable():
    res = verdict(remediate_fn=lambda *_a: 1 / 0)
    assert res["verdict"] == "YELLOW" and res["remediation"]["status"] == "unavailable"


def test_no_remediation_for_red_or_when_skipped():
    assert verdict(remediate_fn=None)["remediation"] is None
    called = []
    res = verdict(leak_fn=lambda _t: {"verdict": "contaminated", "reason": "x"},
                  remediate_fn=lambda *a: called.append(a))
    assert res["verdict"] == "RED" and not called and res["remediation"] is None


# ---------------------------------------------------------------- routes

def test_gate_route_exposes_new_optional_fields_and_recent_keys(monkeypatch):
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": "Summary."})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": "needs_review", "confidence": 0.7})
    body = TestClient(api.app).post("/gate", json={"diff": QUARANTINE_DIFF}).json()
    assert body["verdict"] == "YELLOW" and body["summary"] == "Summary."
    assert body["advisory"]["confidence"] == 0.7
    assert body["remediation"]["status"] == "unavailable"
    row = TestClient(api.app).get("/v1/_debug/recent").json()["requests"][-1]
    assert {"id", "verdict", "why", "served_by", "cost", "metering", "latency"} <= set(row)
    assert row["summary"] == "Summary." and row["advisory"]["merge_ready"] is False


def test_gate_route_recent_row_keeps_seven_keys_without_advisory():
    TestClient(api.app).post("/gate", json={"diff": QUARANTINE_DIFF})
    row = api.get_recent()[-1]
    assert set(row) == {"id", "verdict", "why", "served_by", "cost", "metering", "latency"}


def test_gate_route_contaminated_is_red(monkeypatch):
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "contaminated", "reason": "verbatim_match"})
    body = TestClient(api.app).post("/gate", json={"diff": QUARANTINE_DIFF}).json()
    assert body["verdict"] == "RED" and "leak:contaminated" in body["why"]


def test_gate_route_leak_exception_is_red(monkeypatch):
    def boom(_t):
        raise RuntimeError("no network")
    monkeypatch.setattr(api, "sie_leak", boom)
    body = TestClient(api.app).post("/gate", json={"diff": QUARANTINE_DIFF}).json()
    assert body["verdict"] == "RED" and "leak:error" in body["why"]


def _verified_proposal_id(monkeypatch, diff):
    import src.agent.remediate as remediate_mod
    monkeypatch.setattr(remediate_mod, "remediate", lambda *_a, **_k: _proposal(diff))
    client = TestClient(api.app)
    body = client.post("/gate", json={"diff": diff}).json()
    assert body["verdict"] == "YELLOW" and "SECRET_TEST_BODY" not in json.dumps(body)
    return body["remediation"]["proposal_id"]


def test_recheck_upgrades_only_with_verified_matching_proposal(monkeypatch):
    pid = _verified_proposal_id(monkeypatch, QUARANTINE_DIFF)
    body = TestClient(api.app).post("/gate/recheck", json={"diff": QUARANTINE_DIFF, "proposal_id": pid}).json()
    assert body["verdict"] == "GREEN" and body["evidence_id"] == api.make_evidence_id(QUARANTINE_DIFF, "GREEN")


def test_recheck_rejects_unknown_id_and_different_diff(monkeypatch):
    pid = _verified_proposal_id(monkeypatch, QUARANTINE_DIFF)
    client = TestClient(api.app)
    assert client.post("/gate/recheck", json={"diff": QUARANTINE_DIFF, "proposal_id": "rp_nope"}).json()["verdict"] == "YELLOW"
    other = client.post("/gate/recheck", json={"diff": QUARANTINE_DIFF + " more", "proposal_id": pid}).json()
    assert other["verdict"] == "YELLOW"


def test_recheck_never_upgrades_red(monkeypatch):
    pid = _verified_proposal_id(monkeypatch, QUARANTINE_DIFF)
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "contaminated", "reason": "x"})
    body = TestClient(api.app).post("/gate/recheck", json={"diff": QUARANTINE_DIFF, "proposal_id": pid}).json()
    assert body["verdict"] == "RED"


def test_recheck_fails_closed_without_readiness(monkeypatch):
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", Path("missing-receipt.json"))
    res = TestClient(api.app).post("/gate/recheck", json={"diff": "x", "proposal_id": "rp_1"})
    assert res.status_code == 503 and res.json()["verdict"] == "RED"


def test_routing_reads_rules(monkeypatch):
    import src.gate.router as router
    rules = {"thresholds": {"route_threshold": 0.31, "rerank_margin": 0.07},
             "routing": {"shed_cutoff_normal": 0.42, "shed_cutoff_burst": 0.88}}
    monkeypatch.setattr(router, "load_thresholds", lambda *_a, **_k: rules)
    body = TestClient(api.app).get("/routing").json()
    assert body["cutoff"] == 0.42 and body["burst_cutoff"] == 0.88 and body["route_threshold"] == 0.31


def test_routing_matches_real_rules_file():
    import yaml
    real = yaml.safe_load((ROOT / "rules.yaml").read_text(encoding="utf-8"))
    assert TestClient(api.app).get("/routing").json()["cutoff"] == real["routing"]["shed_cutoff_normal"]


def test_routing_fails_closed_when_rules_unreadable(monkeypatch):
    import src.gate.router as router
    monkeypatch.setattr(router, "load_thresholds", lambda *_a, **_k: {})
    assert TestClient(api.app).get("/routing").status_code == 503


def test_cors_preflight_allows_configured_origin_without_credentials():
    res = TestClient(api.app).options("/gate", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, X-Approver-ID"})
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-credentials" not in res.headers
    assert "POST" in res.headers["access-control-allow-methods"]
    assert "DELETE" not in res.headers["access-control-allow-methods"]


def test_cors_rejects_unlisted_origin_and_exposes_route_header():
    client = TestClient(api.app)
    res = client.options("/gate", headers={"Origin": "http://evil.example",
                                           "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in res.headers
    ok = client.post("/gate", json={"diff": QUARANTINE_DIFF}, headers={"Origin": "http://127.0.0.1:3000"})
    assert "x-batongate-route" in ok.headers["access-control-expose-headers"].lower()


def test_ui_serves_cockpit_and_index_lists_endpoints():
    client = TestClient(api.app)
    ui = client.get("/ui")
    assert ui.status_code == 200 and ui.headers["content-type"].startswith("text/html")
    assert ui.content == (ROOT / "ui" / "cockpit.html").read_bytes()
    index = client.get("/").json()
    assert "POST /gate" in index["endpoints"] and "GET /ui" in index["endpoints"]


def test_no_static_mounts_expose_repo_dirs():
    assert not [r for r in api.app.routes if type(r).__name__ == "Mount" and getattr(r, "name", "") == "static"]
    for path in ("/ledger/audit.jsonl", "/.env", "/evidence/evidence.json"):
        assert TestClient(api.app).get(path).status_code == 404


def test_recheck_upgrade_drops_stale_remediation_pending_reason(monkeypatch):
    pid = _verified_proposal_id(monkeypatch, QUARANTINE_DIFF)
    body = TestClient(api.app).post("/gate/recheck", json={"diff": QUARANTINE_DIFF, "proposal_id": pid}).json()
    assert body["verdict"] == "GREEN"
    assert not any(r.startswith("remediation pending") for r in body["why"])
    assert "recheck: verified remediation + full gate not RED" in body["why"]
    assert any(r.startswith("quarantine") for r in body["why"])  # other reasons are kept

