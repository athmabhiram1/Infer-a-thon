"""Run evidence built from a real (fixture) ledger + prewarm receipt."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from src.ledger import worm
from src.ledger.evidence import EvidenceSourceError, collect_run_evidence, validate_run_evidence


def _verdict(v, **kw):
    return {"action": "gate.verdict", "verdict": v, "evidence_id": f"ev_{v}",
            "metering": kw.get("metering"), "served_by": "local"}


def _make(tmp_path, entries, receipt=True):
    ledger = tmp_path / "audit.jsonl"
    for e in entries:
        worm.append(str(ledger), e)
    pre = tmp_path / "prewarm.json"
    if receipt:
        pre.write_text(json.dumps({
            "schema": "x", "startup_id": "s1", "warm_ms": 4321,
            "models": [{"role": "embed", "model_id": "BAAI/bge-m3"},
                       {"role": "guard_qwen", "model_id": "Qwen/Qwen3Guard-Gen-4B"}],
        }), encoding="utf-8")
    detail = tmp_path / "detail.json"
    detail.write_text(json.dumps({"models": [{"model_id": "BAAI/bge-m3", "warm_ms": 99}]}), encoding="utf-8")
    return ledger, pre, detail


def _collect(tmp_path, ledger, pre, detail):
    return collect_run_evidence(run_id="run1", worm_path=str(ledger), prewarm_path=str(pre),
                                prewarm_detail_path=str(detail), manifest_path=str(tmp_path / "nomanifest.json"))


def test_full_run_evidence_from_real_sources_passes(tmp_path):
    entries = [_verdict("GREEN", metering={"served_by": "local", "credits_debited": 1}),
               _verdict("RED"), {"action": "sre.check", "ok": True}]
    ledger, pre, detail = _make(tmp_path, entries)
    ev = _collect(tmp_path, ledger, pre, detail)
    assert ev["verdict"] == "PASS" and validate_run_evidence(ev)
    assert [d["action"] for d in ev["demo"]] == ["GREEN", "RED", "SRE"]
    assert ev["warm_ms"] == 4321 and ev["worm"]["entries"] == 3 and ev["worm"]["chain_valid"]
    assert ev["metering_sample"] == {"served_by": "local", "credits_debited": 1}
    assert [g["model_id"] for g in ev["guards"]] == ["Qwen/Qwen3Guard-Gen-4B"]
    assert {m["model_id"]: m.get("warm_ms") for m in ev["models"]}["BAAI/bge-m3"] == 99
    assert all(d["entry_hash"] for d in ev["demo"])


def test_missing_prewarm_receipt_is_fail_with_null_warm_ms(tmp_path):
    ledger, pre, detail = _make(tmp_path, [_verdict("GREEN"), _verdict("RED"), {"action": "sre.check"}], receipt=False)
    ev = _collect(tmp_path, ledger, pre, detail)
    assert ev["warm_ms"] is None and ev["verdict"] == "FAIL" and validate_run_evidence(ev)


def test_missing_required_demo_action_is_fail(tmp_path):
    ledger, pre, detail = _make(tmp_path, [_verdict("GREEN"), _verdict("RED")])
    ev = _collect(tmp_path, ledger, pre, detail)
    assert ev["verdict"] == "FAIL"


def test_no_gate_verdicts_raises_explicit_error(tmp_path):
    ledger, pre, detail = _make(tmp_path, [{"action": "sre.check"}])
    with pytest.raises(EvidenceSourceError, match="no gate.verdict entries"):
        _collect(tmp_path, ledger, pre, detail)


def test_missing_or_broken_ledger_raises(tmp_path):
    with pytest.raises(EvidenceSourceError, match="ledger not found"):
        collect_run_evidence(run_id="r", worm_path=str(tmp_path / "none.jsonl"))
    ledger, pre, detail = _make(tmp_path, [_verdict("GREEN")])
    import os
    import stat
    os.chmod(ledger, stat.S_IRUSR | stat.S_IWUSR)
    ledger.write_text(ledger.read_text(encoding="utf-8").replace("GREEN", "RED"), encoding="utf-8")
    with pytest.raises(EvidenceSourceError, match="chain is invalid"):
        _collect(tmp_path, ledger, pre, detail)


def test_cli_build_then_check_roundtrip(tmp_path):
    ledger, pre, detail = _make(tmp_path, [_verdict("GREEN"), _verdict("RED"), {"action": "sre.re-gate"}])
    out = tmp_path / "evidence" / "evidence.json"
    run = subprocess.run([sys.executable, "scripts/build_evidence.py", "--run-id", "r9", "--worm", str(ledger),
                          "--prewarm", str(pre), "--prewarm-detail", str(detail),
                          "--manifest", str(tmp_path / "m.json"), "--out", str(out)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    chk = subprocess.run([sys.executable, "scripts/check_evidence.py", str(out.parent)], capture_output=True, text=True)
    assert chk.returncode == 0 and "EVIDENCE PASS" in chk.stdout
    ver = subprocess.run([sys.executable, "scripts/build_evidence.py", "--verify", str(out)], capture_output=True, text=True)
    assert ver.returncode == 0


def test_cli_without_verdicts_reports_explicitly(tmp_path):
    ledger, pre, detail = _make(tmp_path, [{"action": "sre.check"}])
    run = subprocess.run([sys.executable, "scripts/build_evidence.py", "--run-id", "r", "--worm", str(ledger),
                          "--prewarm", str(pre), "--out", str(tmp_path / "e.json")], capture_output=True, text=True)
    assert run.returncode == 2 and "no gate.verdict entries" in run.stdout
    assert not (tmp_path / "e.json").exists()


def test_check_evidence_empty_dir_message(tmp_path):
    chk = subprocess.run([sys.executable, "scripts/check_evidence.py", str(tmp_path)], capture_output=True, text=True)
    assert chk.returncode == 1 and "no evidence bundles found" in chk.stdout
