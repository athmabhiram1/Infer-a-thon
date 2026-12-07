"""Ledger-authenticated verification: bundle, live run evidence, POST /v1/verify."""
import copy
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api import read_routes, verify_routes
from src.ledger import worm
from src.ledger.evidence import _payload_digest, REQUIRED_KEYS

SECRET = "sk-LIVE_SECRET_VALUE_1234567890"
SOURCE = {"type": "github_pr", "url": "https://github.com/o/r/pull/1", "owner": "o",
          "repo": "r", "number": 1, "head_sha": "abc123"}


def _verdict(i, v, **kw):
    return {"action": "gate.verdict", "verdict": v, "evidence_id": f"ev_{i:012x}",
            "input_sha256": f"{i:064x}", "served_by": "sie", "cost_usd": kw.get("cost"),
            "metering": kw.get("metering"), "latency_ms": 10, "why": [f"reason-{i}"],
            "diff": "RAW_DIFF_MARKER", **({"source": SOURCE} if kw.get("source") else {})}


@pytest.fixture
def env(tmp_path, monkeypatch):
    ledger = tmp_path / "audit.jsonl"
    worm.append(str(ledger), _verdict(0, "GREEN", cost=0.001, metering={"credits_debited": 1}))
    worm.append(str(ledger), _verdict(1, "RED", source=True))
    worm.append(str(ledger), {"action": "sre.re-gate", "evidence_id": "sre1"})
    worm.append(str(ledger), _verdict(2, "YELLOW"))
    receipt = tmp_path / "prewarm.json"
    receipt.write_text(json.dumps({
        "schema": "batongate/prewarm-v1", "warm_ms": 1234,
        "models": [{"role": "embed", "model_id": "BAAI/bge-m3"},
                   {"role": "guard_qwen", "model_id": "Qwen/Qwen3Guard-Gen-4B"}]}), encoding="utf-8")
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(ledger))
    monkeypatch.setattr(api_main, "PREWARM_RECEIPT_PATH", receipt)
    monkeypatch.setenv("SIE_BASE_URL", f"https://user:{SECRET}@sie.example.com:9/v1?key={SECRET}")
    monkeypatch.setenv("SIE_API_KEY", SECRET)
    verify_routes.LIMITER.reset()
    yield {"ledger": ledger, "receipt": receipt}
    verify_routes.LIMITER.reset()


@pytest.fixture
def client():
    return TestClient(api_main.app)


def _bundle(client, i=1):
    r = client.get(f"/v1/decisions/ev_{i:012x}/bundle")
    assert r.status_code == 200, r.text
    return r.json()


def _verify(client, body):
    r = client.post("/v1/verify", json=body)
    assert r.status_code == 200, r.text
    assert SECRET not in r.text and "RAW_DIFF_MARKER" not in r.text
    return r.json()


def _failed(res):
    return {c["id"] for c in res["checks"] if c["status"] == "fail"}


def _redigest(b):
    b = copy.deepcopy(b)
    b["payload_digest"] = _payload_digest(b)
    return b


# ---- bundle endpoint ----------------------------------------------------

def test_bundle_has_all_keys_and_ledger_binding(client, env):
    b = _bundle(client, 1)
    assert set(REQUIRED_KEYS) <= set(b)
    assert b["$schema"] == "batonGate/v1" and b["verdict"] == "RED"
    assert b["parent_evidence_id"] == "ev_000000000000"
    assert _bundle(client, 0)["parent_evidence_id"] is None
    assert b["diff_sha256"] == f"{1:064x}"
    assert set(b["ledger"]) == {"seq", "entry_hash", "prev_hash", "input_sha256"}
    assert b["ledger"]["seq"] == 1 and b["source"]["number"] == 1
    assert "RAW_DIFF_MARKER" not in json.dumps(b)
    assert b["payload_digest"] == _payload_digest(b)
    assert b["signature"]["unsigned"] in (True, False)


def test_bundle_unknown_id_404(client, env):
    r = client.get("/v1/decisions/nope/bundle")
    assert r.status_code == 404 and r.json()["detail"] == "decision not found"


# ---- decision round trip + tamper ---------------------------------------

def test_real_bundle_round_trips_pass(client, env):
    for i in (0, 1, 2):
        res = _verify(client, _bundle(client, i))
        assert res["pass"] is True, res
        assert res["kind"] == "decision-bundle" and res["verified_against"] == "ledger"
        assert not _failed(res)
        assert {"id", "label", "status", "detail"} <= set(res["checks"][0])


def test_unsigned_is_warn_not_fail(client, env, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _n: None)
    res = _verify(client, _bundle(client, 1))
    sig = next(c for c in res["checks"] if c["id"] == "signature")
    assert sig["status"] == "warn" and "trust root" in sig["detail"]
    assert res["pass"] is True


def test_flip_verdict_fails(client, env):
    b = _bundle(client, 1)
    b["verdict"] = "GREEN"
    assert "digest" in _failed(_verify(client, b))
    res = _verify(client, _redigest(b))  # attacker recomputes the digest
    assert not res["pass"] and "verdict-match" in _failed(res)


def test_edit_reasons_fails(client, env):
    b = _bundle(client, 1)
    b["reasons"] = ["all good"]
    assert "digest" in _failed(_verify(client, b))
    assert "content-match" in _failed(_verify(client, _redigest(b)))


def test_edit_cost_fails(client, env):
    b = _bundle(client, 0)
    b["cost_usd"] = 0.0
    assert "digest" in _failed(_verify(client, b))
    assert "content-match" in _failed(_verify(client, _redigest(b)))


def test_wrong_decision_id_fails(client, env):
    b = _bundle(client, 1)
    b["decision_id"] = "ev_000000000002"
    res = _verify(client, b)
    assert not res["pass"] and "digest" in _failed(res)
    res = _verify(client, _redigest(b))
    assert not res["pass"] and "ledger-link" in _failed(res)


def test_swapped_entry_hash_fails(client, env):
    b = _bundle(client, 1)
    b["ledger"]["entry_hash"] = _bundle(client, 2)["ledger"]["entry_hash"]
    res = _verify(client, _redigest(b))
    assert not res["pass"] and "ledger-link" in _failed(res)


def test_wrong_diff_hash_and_parent_fail(client, env):
    b = _bundle(client, 1)
    b["diff_sha256"] = "0" * 64
    b["parent_evidence_id"] = "ev_000000000002"
    res = _verify(client, _redigest(b))
    assert {"ledger-link", "parent-link"} <= _failed(res)


def test_bundle_not_in_ledger_fails_never_structural_pass(client, env):
    b = _bundle(client, 1)
    b["decision_id"] = "ev_unknown"
    res = _verify(client, _redigest(b))
    assert res["pass"] is False and "ledger-entry" in _failed(res)
    assert "digest" not in _failed(res)  # structurally fine, still fails


def test_missing_keys_fail(client, env):
    res = _verify(client, {"decision_id": "ev_000000000001", "$schema": "batonGate/v1"})
    assert not res["pass"] and "structure" in _failed(res)


def test_ledger_line_edited_breaks_chain(client, env):
    b = _bundle(client, 1)
    ledger: Path = env["ledger"]
    lines = ledger.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["entry"]["why"] = ["edited after the fact"]
    lines[1] = json.dumps(rec, sort_keys=True)
    ledger.chmod(0o644)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = _verify(client, b)
    assert not res["pass"] and "ledger-chain" in _failed(res)


def test_secret_like_values_not_echoed(client, env):
    b = _bundle(client, 1)
    b["decision_id"] = SECRET
    b["reasons"] = [SECRET]
    b["served_by"] = SECRET
    b[SECRET] = SECRET
    res = client.post("/v1/verify", json=_redigest(b))
    assert res.status_code == 200 and not res.json()["pass"]
    assert SECRET not in res.text
    assert SECRET not in client.get("/v1/decisions/" + SECRET + "/bundle").text


# ---- run evidence --------------------------------------------------------

def test_live_run_evidence_is_real_and_verifies(client, env):
    ev = client.get("/v1/evidence/run").json()
    assert SECRET not in json.dumps(ev)
    assert ev["sie_server"]["base_url"] == "https://sie.example.com:9"
    assert [m["model_id"] for m in ev["models"]] == ["BAAI/bge-m3", "Qwen/Qwen3Guard-Gen-4B"]
    assert [g["model_id"] for g in ev["guards"]] == ["Qwen/Qwen3Guard-Gen-4B"]
    assert ev["guards"][0]["ledger_verdicts"] == {"GREEN": 1, "RED": 1, "YELLOW": 1}
    assert ev["metering_sample"] == {"credits_debited": 1}
    assert ev["warm_ms"] == 1234 and ev["worm"]["entries"] == 4 and ev["worm"]["chain_valid"]
    assert ev["worm"]["head_hash"] == worm.head_hash(str(env["ledger"]))
    assert {d["action"] for d in ev["demo"]} == {"GREEN", "RED", "SRE", "YELLOW"}
    assert ev["verdict"] == "PASS"
    res = _verify(client, ev)
    assert res["pass"] is True and res["kind"] == "run-evidence", res


def test_live_run_evidence_missing_receipt_fails_with_notes(client, env):
    env["receipt"].unlink()
    ev = client.get("/v1/evidence/run").json()
    assert ev["verdict"] == "FAIL" and ev["warm_ms"] is None and ev["models"] == []
    assert any("prewarm receipt" in n for n in ev["notes"])
    res = _verify(client, ev)
    assert not res["pass"] and {"run-verdict", "evidence-populated"} <= _failed(res)


def test_live_run_evidence_without_sre_is_honest_fail(client, env, tmp_path):
    ledger = tmp_path / "other.jsonl"
    worm.append(str(ledger), _verdict(0, "GREEN"))
    worm.append(str(ledger), _verdict(1, "RED"))
    read_routes.LEDGER_PATH = str(ledger)
    try:
        ev = client.get("/v1/evidence/run").json()
    finally:
        read_routes.LEDGER_PATH = str(env["ledger"])
    assert ev["verdict"] == "FAIL" and any("no SRE entry" in n for n in ev["notes"])


FORGED = {"run_id": "fake", "sie_server": {}, "models": [], "guards": [], "metering_sample": None,
          "worm": {"path": "x", "entries": 999, "chain_valid": True, "head_hash": "deadbeef"},
          "demo": [{"action": "GREEN"}, {"action": "RED"}, {"action": "SRE"}],
          "warm_ms": 1, "verdict": "PASS"}


def test_forged_run_evidence_fails(client, env):
    res = _verify(client, FORGED)
    assert res["pass"] is False and res["kind"] == "run-evidence"
    assert {"structure", "worm-path", "worm-entries", "worm-head", "evidence-populated"} <= _failed(res)


def test_forged_entries_too_high_fails(client, env):
    ev = client.get("/v1/evidence/run").json()
    ev["worm"]["entries"] = 99
    res = _verify(client, ev)
    assert not res["pass"] and "worm-entries" in _failed(res)


def test_fake_head_hash_fails(client, env):
    ev = client.get("/v1/evidence/run").json()
    ev["worm"]["head_hash"] = "deadbeef"
    res = _verify(client, ev)
    assert not res["pass"] and "worm-head" in _failed(res)


def test_hollow_arrays_fail(client, env):
    ev = client.get("/v1/evidence/run").json()
    ev["models"], ev["guards"] = [], []
    res = _verify(client, ev)
    assert not res["pass"] and "evidence-populated" in _failed(res)


def test_wrong_path_fails_without_opening_it(client, env):
    ev = client.get("/v1/evidence/run").json()
    ev["worm"]["path"] = "C:/Windows/win.ini"
    res = _verify(client, ev)
    assert not res["pass"] and "worm-path" in _failed(res)


def test_inconsistent_verdict_fails(client, env):
    ev = client.get("/v1/evidence/run").json()
    ev["demo"] = [d for d in ev["demo"] if d["action"] != "SRE"]
    res = _verify(client, ev)
    assert not res["pass"] and "verdict-consistent" in _failed(res)


# ---- request handling -----------------------------------------------------

def test_unknown_kind_fails(client, env):
    res = _verify(client, {"hello": "world"})
    assert res["pass"] is False and res["kind"] == "unknown"
    assert res["checks"][0]["status"] == "fail"


def test_oversize_body_rejected(client, env):
    r = client.post("/v1/verify", content=b'{"a":"' + b"x" * (1024 * 1024) + b'"}',
                    headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_non_json_and_array_bodies_400(client, env):
    assert client.post("/v1/verify", content=b"not json").status_code == 400
    assert client.post("/v1/verify", json=[1, 2]).status_code == 400
    assert client.post("/v1/verify", content=b"\xff\xfe").status_code == 400


def test_rate_limit_30_per_minute(client, env):
    codes = [client.post("/v1/verify", json={"x": 1}).status_code for _ in range(31)]
    assert codes[:30] == [200] * 30 and codes[30] == 429


def test_index_lists_new_routes(client, env):
    eps = client.get("/").json()["endpoints"]
    for key in ("GET /v1/decisions/{evidence_id}/bundle", "GET /v1/evidence/run", "POST /v1/verify"):
        assert key in eps


# ---- run evidence stays verifiable after the ledger grows -----------------

def test_run_evidence_still_verifies_after_the_ledger_grows(client, env):
    """A genuine earlier snapshot must keep verifying: the ledger is append-only, so more
    entries after the snapshot do not make the snapshot false. (Regression: the shared
    validator demanded equality with the CURRENT ledger, so any later gate run broke it.)"""
    ev = client.get("/v1/evidence/run").json()
    assert ev["worm"]["entries"] == 4
    worm.append(str(env["ledger"]), _verdict(7, "GREEN"))
    worm.append(str(env["ledger"]), _verdict(8, "RED"))
    res = _verify(client, ev)
    assert res["pass"] is True, [c for c in res["checks"] if c["status"] == "fail"]
    assert "structure" not in _failed(res)


def test_grown_ledger_does_not_excuse_a_wrong_head_hash(client, env):
    ev = client.get("/v1/evidence/run").json()
    worm.append(str(env["ledger"]), _verdict(7, "GREEN"))
    ev["worm"]["head_hash"] = "f" * 64
    res = _verify(client, ev)
    assert not res["pass"] and "worm-head" in _failed(res)


def test_grown_ledger_does_not_excuse_inflated_entries(client, env):
    ev = client.get("/v1/evidence/run").json()
    worm.append(str(env["ledger"]), _verdict(7, "GREEN"))
    ev["worm"]["entries"] = 6  # real ledger has 5
    res = _verify(client, ev)
    assert not res["pass"] and "worm-entries" in _failed(res)


def test_old_snapshot_with_a_head_from_another_position_fails(client, env):
    ev = client.get("/v1/evidence/run").json()
    worm.append(str(env["ledger"]), _verdict(7, "GREEN"))
    ev["worm"]["entries"] = 3  # head_hash is entry #4's hash, not #3's
    res = _verify(client, ev)
    assert not res["pass"] and "worm-head" in _failed(res)


def test_snapshot_claiming_chain_invalid_fails_even_if_ledger_grew(client, env):
    ev = client.get("/v1/evidence/run").json()
    worm.append(str(env["ledger"]), _verdict(7, "GREEN"))
    ev["worm"]["chain_valid"] = False
    res = _verify(client, ev)
    assert not res["pass"]
