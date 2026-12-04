from __future__ import annotations

from pathlib import Path

import pytest

from scripts.verify_metering import check_entry
from scripts.check_evidence import check_file


ROOT = Path(__file__).resolve().parents[1]


def test_metering_verifier_accepts_worm_record_with_unknown_usd() -> None:
    record = {
        "seq": 0,
        "prev_hash": "GENESIS",
        "entry": {
            "action": "gate.verdict",
            "served_by": "dedicated",
            "cost_usd": None,
            "latency_ms": 12,
            "metering": {"served_by": "dedicated", "credits_debited": 4},
        },
        "entry_hash": "recorded-by-worm",
    }
    assert check_entry(record) is None


def test_metering_verifier_rejects_boolean_usd() -> None:
    assert check_entry({
        "served_by": "local", "cost_usd": True, "latency_ms": 4,
    }) == "bad cost_usd: True"


def test_make_verify_points_at_existing_eval_and_worm_paths() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "python eval/eval_lane1.py --no-write" in makefile
    assert "python -m pytest -q" in makefile
    assert "python scripts/verify_metering.py ledger/audit.jsonl" in makefile
    assert "python src/freezer/freeze.py --verify freezer/manifest.json --require-complete" in makefile


def test_metering_verifier_excludes_non_gate_events_from_exactness_denominator(tmp_path) -> None:
    from src.ledger.worm import append
    from scripts.verify_metering import verify

    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "sre.check", "verdict": "RED"})
    append(str(ledger), {
        "action": "gate.verdict",
        "served_by": None,
        "cost_usd": None,
        "latency_ms": 7,
    })

    good, total, bad = verify(str(ledger))

    assert (good, total, bad) == (1, 1, [])


def test_metering_cli_rejects_fewer_than_twenty_gate_rows(tmp_path, monkeypatch, capsys) -> None:
    import sys

    from scripts import verify_metering
    from src.ledger.worm import append

    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {
        "action": "gate.verdict",
        "served_by": None,
        "cost_usd": None,
        "latency_ms": 7,
    })
    monkeypatch.setattr(sys, "argv", ["verify_metering.py", str(ledger)])

    with pytest.raises(SystemExit) as exit_info:
        verify_metering.main()

    assert exit_info.value.code == 1
    assert "METERING EXACT: 1/1" in capsys.readouterr().out


def test_evidence_directory_checker_accepts_run_level_bundle(tmp_path) -> None:
    import json

    from src.ledger.evidence import build_run_evidence
    from src.ledger.worm import append

    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"action": "gate.verdict", "verdict": "RED"})
    evidence = build_run_evidence(
        run_id="run-checker",
        sie_server={"reachable": None},
        models=[],
        guards=[],
        metering_sample=None,
        worm_path=str(ledger),
        demo=[{"action": "GREEN"}, {"action": "RED"}, {"action": "SRE"}],
        warm_ms=3,
    )
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence), encoding="utf-8")

    assert check_file(str(path), str(tmp_path))


def test_evidence_checker_rejects_non_object_json(tmp_path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text("null", encoding="utf-8")

    assert not check_file(str(path), str(tmp_path))
