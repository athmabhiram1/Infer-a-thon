from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.sre.dangling import analyze_webhooks


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "evals" / "sre" / "traps.jsonl"
FIXED_NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)


def load_cases() -> list[dict[str, str]]:
    return [
        json.loads(line)
        for line in CORPUS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["case_id"])
def test_sre_trap_corpus(case: dict[str, str]) -> None:
    findings = analyze_webhooks(
        (ROOT / case["webhook"]).read_text(encoding="utf-8"),
        (ROOT / case["services"]).read_text(encoding="utf-8"),
        (ROOT / case["endpoints"]).read_text(encoding="utf-8"),
        now=FIXED_NOW,
        own_namespace="default",
    )
    assert findings[0]["verdict"] == case["expected"]


def test_sre_trap_corpus_meets_twenty_case_floor() -> None:
    assert len(load_cases()) >= 20


def test_deleted_webhook_fixture_matches_its_declared_contract() -> None:
    contract = json.loads((ROOT / "evals" / "sre" / "webhook_deleted.json").read_text())
    inputs = contract["input"]
    findings = analyze_webhooks(
        (ROOT / inputs["webhook_yaml"]).read_text(encoding="utf-8"),
        (ROOT / inputs["services_yaml"]).read_text(encoding="utf-8"),
        (ROOT / inputs["endpointslices_yaml"]).read_text(encoding="utf-8"),
        now=FIXED_NOW,
        own_namespace="default",
    )
    assert findings[0]["verdict"] == contract["expected"]["verdict"]
    assert findings[0]["missing_backend"] is contract["expected"]["missing_backend"]
