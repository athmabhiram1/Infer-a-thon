from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.ledger.worm import append

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "fixtures" / "seed"


def run_script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


def test_verify_chain_valid_ledger_exits_zero(tmp_path) -> None:
    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "gate.verdict", "verdict": "GREEN"})
    result = run_script("scripts/verify_chain.py", str(ledger))
    assert (result.returncode, result.stdout.strip()) == (0, "CHAIN VALID")


def test_verify_chain_tampered_ledger_is_broken_exit_one(tmp_path) -> None:
    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "gate.verdict", "verdict": "GREEN"})
    ledger.chmod(0o600)
    ledger.write_text(ledger.read_text(encoding="utf-8").replace("GREEN", "RED"), encoding="utf-8")
    result = run_script("scripts/verify_chain.py", str(ledger))
    assert (result.returncode, result.stdout.strip()) == (1, "CHAIN BROKEN")


@pytest.mark.parametrize("content", [None, "", "\n \n"], ids=["missing", "empty", "blank-lines"])
def test_verify_chain_no_entries_is_unverifiable_exit_two_not_broken(tmp_path, content) -> None:
    ledger = tmp_path / "audit.jsonl"
    if content is not None:
        ledger.write_text(content, encoding="utf-8")
    result = run_script("scripts/verify_chain.py", str(ledger))
    assert result.returncode == 2
    assert result.stdout.startswith("CHAIN UNVERIFIABLE:")
    assert "BROKEN" not in result.stdout


def test_committed_seed_passes_every_verification_script() -> None:
    ledger = "fixtures/seed/audit.sample.jsonl"
    evidence = "fixtures/seed/evidence.sample.json"
    for args in (
        ("scripts/verify_chain.py", ledger),
        ("scripts/build_evidence.py", "--verify", evidence),
        ("scripts/check_evidence.py", evidence),
        ("scripts/verify_metering.py", ledger),
    ):
        result = run_script(*args)
        assert result.returncode == 0, (args, result.stdout, result.stderr)


def test_seed_evidence_points_at_seed_ledger_and_does_not_claim_a_warm_run() -> None:
    evidence = json.loads((SEED / "evidence.sample.json").read_text(encoding="utf-8"))
    assert evidence["worm"]["path"] == "fixtures/seed/audit.sample.jsonl"
    assert evidence["worm"]["chain_valid"] is True
    assert {"GREEN", "RED", "SRE"} <= {item["action"] for item in evidence["demo"]}
    assert evidence["warm_ms"] is None and evidence["verdict"] == "FAIL"


def test_tampered_seed_copy_fails_the_chain(tmp_path) -> None:
    text = (SEED / "audit.sample.jsonl").read_text(encoding="utf-8")
    copy = tmp_path / "audit.sample.jsonl"
    copy.write_text(text.replace('"RED"', '"GREEN"', 1), encoding="utf-8")
    assert run_script("scripts/verify_chain.py", str(copy)).returncode == 1


def test_makefile_verify_sample_is_explicit_and_real_verify_is_unchanged() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    verify = makefile.split("\nverify:\n", 1)[1].split("\nverify-sample:", 1)[0]
    for real in (
        "python scripts/verify_chain.py ledger/audit.jsonl",
        "python scripts/build_evidence.py --verify evidence/evidence.json",
        "python scripts/check_evidence.py evidence/",
        "python scripts/verify_metering.py ledger/audit.jsonl",
    ):
        assert real in verify
    assert "fixtures/seed" not in verify
    sample = makefile.split("\nverify-sample:\n", 1)[1].split("\nseed:", 1)[0]
    assert "SAMPLE data" in sample
    for sample_cmd in (
        "scripts/verify_chain.py fixtures/seed/audit.sample.jsonl",
        "scripts/build_evidence.py --verify fixtures/seed/evidence.sample.json",
        "scripts/check_evidence.py fixtures/seed/evidence.sample.json",
        "scripts/verify_metering.py fixtures/seed/audit.sample.jsonl",
    ):
        assert sample_cmd in sample
