"""Evidence loop tests — offline, stdlib + pytest only."""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ledger.evidence import pack, sign, verify_bundle, write_bundle  # noqa: E402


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
