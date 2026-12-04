from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from src.gate.approval import consume_approval, issue_approval
from src.ledger.worm import verify


NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def test_token_is_bound_to_evidence_and_consumed_once(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    evidence_id = "ev_abc123"
    token = issue_approval(evidence_id, database, now=NOW)
    assert token == hashlib.sha256(evidence_id.encode()).hexdigest()

    accepted = consume_approval(token, evidence_id, database, audit, now=NOW)
    replay = consume_approval(token, evidence_id, database, audit, now=NOW)
    wrong_evidence = consume_approval(token, "ev_other", database, audit, now=NOW)

    assert accepted.allowed is True
    assert replay.allowed is False
    assert wrong_evidence.allowed is False
    with audit.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    assert len(rows) == 2
    assert all(row["entry"]["verdict"] == "RED" for row in rows)
    assert verify(str(audit)) is True


def test_expired_token_is_denied_and_logged(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    token = issue_approval("ev_expire", database, now=NOW)
    expired = consume_approval(
        token,
        "ev_expire",
        database,
        audit,
        now=NOW + timedelta(seconds=120),
    )
    assert expired.allowed is False
    assert "expired" in expired.reason
    assert verify(str(audit)) is True
