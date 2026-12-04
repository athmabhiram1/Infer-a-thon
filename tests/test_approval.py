from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from src.gate.approval import ApprovalError, consume_approval, issue_approval
from src.ledger.worm import verify


NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
EVIDENCE_ID = "ev_abc123"
INPUT_SHA256 = "a" * 64
APPROVER_ID = "human-reviewer"


def test_issue_rejects_sha256_digest_with_embedded_whitespace(tmp_path) -> None:
    malformed_digest = "a" * 30 + "  " + "a" * 32

    with pytest.raises(ApprovalError, match="SHA-256 hex digest"):
        issue_approval(EVIDENCE_ID, malformed_digest, APPROVER_ID, tmp_path / "approvals.sqlite3", now=NOW)


def test_issued_token_is_random_url_safe_and_only_digest_is_stored(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    first_token = issue_approval(EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, now=NOW)
    second_token = issue_approval("ev_other", INPUT_SHA256, APPROVER_ID, database, now=NOW)

    assert first_token != second_token
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", first_token)
    with sqlite3.connect(database) as connection:
        stored_tokens = [row[0] for row in connection.execute("SELECT token FROM approvals")]
    assert hashlib.sha256(first_token.encode()).hexdigest() in stored_tokens
    assert first_token not in stored_tokens


def test_token_is_bound_to_evidence_input_and_approver_and_consumed_once(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    token = issue_approval(EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, now=NOW)

    wrong_evidence = consume_approval(token, "ev_other", INPUT_SHA256, APPROVER_ID, database, audit, now=NOW)
    wrong_input = consume_approval(token, EVIDENCE_ID, "b" * 64, APPROVER_ID, database, audit, now=NOW)
    wrong_approver = consume_approval(token, EVIDENCE_ID, INPUT_SHA256, "other-reviewer", database, audit, now=NOW)
    accepted = consume_approval(token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit, now=NOW)
    replay = consume_approval(token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit, now=NOW)

    assert wrong_evidence.allowed is False
    assert wrong_input.allowed is False
    assert wrong_approver.allowed is False
    assert accepted.allowed is True
    assert replay.allowed is False
    with audit.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    assert len(rows) == 4
    assert all(row["entry"]["verdict"] == "RED" for row in rows)
    assert all(token not in line for line in audit.read_text(encoding="utf-8").splitlines())
    assert verify(str(audit)) is True


def test_legacy_deterministic_token_rows_are_ignored(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    legacy_token = hashlib.sha256(EVIDENCE_ID.encode()).hexdigest()
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE approvals (token TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, "
            "expires_at REAL NOT NULL, used_at REAL)"
        )
        connection.execute(
            "INSERT INTO approvals VALUES (?, ?, ?, NULL)",
            (legacy_token, EVIDENCE_ID, NOW.timestamp() + 120),
        )

    decision = consume_approval(
        legacy_token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit, now=NOW
    )

    assert decision.allowed is False
    assert decision.reason == "approval token is unknown"
    assert legacy_token not in audit.read_text(encoding="utf-8")


def test_token_expires_at_120_second_boundary(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    token = issue_approval(EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, now=NOW)
    accepted = consume_approval(
        token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit,
        now=NOW + timedelta(seconds=119),
    )
    assert accepted.allowed is True

    expired_token = issue_approval("ev_expire", INPUT_SHA256, APPROVER_ID, database, now=NOW)
    expired = consume_approval(
        expired_token, "ev_expire", INPUT_SHA256, APPROVER_ID, database, audit,
        now=NOW + timedelta(seconds=120),
    )
    assert expired.allowed is False
    assert "expired" in expired.reason


def test_fresh_token_can_be_issued_after_previous_token_expires(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    audit = tmp_path / "audit.jsonl"
    first_token = issue_approval(EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, now=NOW)
    second_token = issue_approval(
        EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database,
        now=NOW + timedelta(seconds=120),
    )

    assert first_token != second_token
    assert consume_approval(
        first_token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit,
        now=NOW + timedelta(seconds=120),
    ).allowed is False
    assert consume_approval(
        second_token, EVIDENCE_ID, INPUT_SHA256, APPROVER_ID, database, audit,
        now=NOW + timedelta(seconds=120),
    ).allowed is True
