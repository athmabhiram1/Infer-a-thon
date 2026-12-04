"""Evidence loop tests — offline, stdlib + pytest only."""
import copy
import json
import os
import stat
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ledger.evidence import (  # noqa: E402
    build_run_evidence,
    pack,
    sign,
    validate_run_evidence,
    verify_bundle,
    write_bundle,
)
from ledger.worm import append, verify  # noqa: E402


def _root_bundle(decision_id="ev_root"):
    b = pack(decision_id, "RED", ["secret"], "local", 0.001, "diff-body")
    return sign(b)


def test_pack_sign_verify_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = _root_bundle("ev_round")
    assert b["$schema"] == "batonGate/v1"
    assert b["parent_evidence_id"] is None
    assert "policy_hash" in b and b["policy_hash"]
    assert "diff_sha256" in b
    write_bundle(b, "evidence")
    ok, reason = verify_bundle(b, "evidence")
    assert ok, reason


def test_parent_link_chain(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = _root_bundle("ev_parent")
    write_bundle(root, "evidence")
    child = pack("ev_child", "GREEN", ["agent-fix"], "local", 0.002,
                 "fixed-diff", parent_evidence_id="ev_parent")
    child = sign(child)
    assert child["parent_evidence_id"] == "ev_parent"
    write_bundle(child, "evidence")
    ok, reason = verify_bundle(child, "evidence")
    assert ok, reason
    # broken link: parent file missing -> fail
    orphan = pack("ev_orphan", "GREEN", ["x"], None, 0.0, "d",
                  parent_evidence_id="ev_nonexistent")
    orphan = sign(orphan)
    ok, _ = verify_bundle(orphan, "evidence")
    assert not ok


def test_tamper_detection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = _root_bundle("ev_tamper")
    evil = copy.deepcopy(b)
    evil["verdict"] = "GREEN" if b["verdict"] != "GREEN" else "RED"
    ok, reason = verify_bundle(evil, "evidence")
    assert not ok and "tamper" in reason.lower() or "digest" in reason.lower()
    # flip one byte of the reasons
    evil2 = copy.deepcopy(b)
    evil2["reasons"] = ["tampered!"]
    ok2, _ = verify_bundle(evil2, "evidence")
    assert not ok2


def test_unsigned_fallback_flagged(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = pack("ev_unsigned", "RED", ["secret"], None, 0.0, "d")
    b = sign(b)  # no cosign on CI/offline -> unsigned fallback
    sig = b.get("signature", {})
    assert sig.get("unsigned") is True
    assert sig.get("reason")
    # unsigned still verifies (chain intact) but is explicitly flagged
    ok, _ = verify_bundle(b, "evidence")
    assert ok


def test_pack_carries_evidence_spec_fields(tmp_path, monkeypatch):
    """pack() output carries the full Lane-2 evidence contract."""
    monkeypatch.chdir(tmp_path)
    import hashlib

    os.makedirs("policies", exist_ok=True)
    with open("policies/guard.yaml", "w", encoding="utf-8") as f:
        f.write("policies: []\n")
    diff = "diff --git a/q.py b/q.py\n+secret = 1\n"
    b = pack("ev_spec", "RED", ["secret"], "local", 0.004, diff)
    assert b["$schema"] == "batonGate/v1"
    assert b["parent_evidence_id"] is None
    assert isinstance(b["policy_hash"], str) and len(b["policy_hash"]) == 64
    assert b["served_by"] == "local"
    assert b["cost_usd"] == 0.004
    assert b["diff_sha256"] == hashlib.sha256(diff.encode()).hexdigest()
    assert b["diff_bytes"] == len(diff.encode())
    assert isinstance(b["payload_digest"], str) and len(b["payload_digest"]) == 64
    b = sign(b)
    assert b["signature"].get("unsigned") is True  # no cosign offline: flagged, never faked
    ok, reason = verify_bundle(b, "evidence")
    assert ok, reason


def test_decision_bundle_preserves_unknown_cost_as_null(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bundle = pack("ev_unknown_cost", "YELLOW", ["unknown-cost"], None, None, "diff")

    assert bundle["cost_usd"] is None


def test_run_evidence_recomputes_worm_validity_and_head(tmp_path):
    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "gate.verdict", "verdict": "RED"})
    evidence = build_run_evidence(
        run_id="run-integrity",
        sie_server={"reachable": None},
        models=[],
        guards=[],
        metering_sample=None,
        worm_path=str(ledger),
        demo=[{"action": "GREEN"}, {"action": "RED"}, {"action": "SRE"}],
        warm_ms=10,
    )
    assert validate_run_evidence(evidence)

    evidence["worm"]["head_hash"] = "forged-head"
    assert not validate_run_evidence(evidence)

    ledger.chmod(0o600)
    ledger.write_text("tampered\n", encoding="utf-8")
    assert not validate_run_evidence(evidence)


def test_worm_detects_tampering_and_exposes_head_hash(tmp_path):
    path = tmp_path / "audit.jsonl"
    first = append(str(path), {"action": "RED"})
    second = append(str(path), {"action": "GREEN"})
    assert first["seq"] == 0
    assert second["seq"] == 1
    assert verify(str(path))
    assert path.read_text(encoding="utf-8").replace("GREEN", "RED")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    path.write_text(path.read_text(encoding="utf-8").replace("GREEN", "RED"), encoding="utf-8")
    assert not verify(str(path))


def test_run_evidence_requires_complete_honest_schema(tmp_path):
    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "RED"})
    evidence = build_run_evidence(
        run_id="run-1",
        sie_server={"reachable": False},
        models=[],
        guards=[{"action": "block"}],
        metering_sample=None,
        worm_path=str(ledger),
        demo=[{"action": "GREEN"}, {"action": "RED"}, {"action": "SRE"}],
        warm_ms=12,
    )
    assert evidence["verdict"] == "PASS"
    assert evidence["metering_sample"] is None
    assert validate_run_evidence(evidence)
    del evidence["warm_ms"]
    assert not validate_run_evidence(evidence)
