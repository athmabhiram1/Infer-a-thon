"""Durable, evidence-bound, single-use approval tokens."""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.ledger.worm import append


APPROVAL_TTL_SECONDS = 120
DEFAULT_APPROVAL_DB = Path("ledger/approvals.sqlite3")
DEFAULT_AUDIT_LOG = Path("ledger/audit.jsonl")


@dataclass(frozen=True)
class ApprovalDecision:
    allowed: bool
    reason: str


class ApprovalError(ValueError):
    """Raised when an approval cannot be issued for an evidence record."""


def issue_approval(
    evidence_id: str,
    input_sha256: str,
    approver_id: str,
    database: str | Path = DEFAULT_APPROVAL_DB,
    *,
    now: datetime | None = None,
) -> str:
    """Issue a random bearer token bound to one input and authenticated reviewer."""
    _validate_binding(evidence_id, input_sha256, approver_id)
    issued_at = _timestamp(now)
    token = secrets.token_urlsafe(32)
    token_digest = _token_digest(token)
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=5, isolation_level=None) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _create_table(connection)
        _migrate_columns(connection)
        active = connection.execute(
            "SELECT 1 FROM approvals WHERE evidence_id = ? AND input_sha256 = ? "
            "AND approver_id = ? AND expires_at > ? AND used_at IS NULL LIMIT 1",
            (evidence_id, input_sha256, approver_id, issued_at),
        ).fetchone()
        if active:
            connection.rollback()
            raise ApprovalError("an active approval already exists for this evidence")
        connection.execute(
            "INSERT INTO approvals(token, evidence_id, input_sha256, approver_id, expires_at, used_at) "
            "VALUES (?, ?, ?, ?, ?, NULL)",
            (token_digest, evidence_id, input_sha256, approver_id, issued_at + APPROVAL_TTL_SECONDS),
        )
        connection.commit()
    return token


def consume_approval(
    token: str | None,
    evidence_id: str,
    input_sha256: str,
    approver_id: str,
    database: str | Path = DEFAULT_APPROVAL_DB,
    audit_log: str | Path = DEFAULT_AUDIT_LOG,
    *,
    now: datetime | None = None,
) -> ApprovalDecision:
    """Atomically consume a token; every denial is written to the WORM ledger."""
    reason = _consume_once(
        token, evidence_id, input_sha256, approver_id, Path(database), _timestamp(now)
    )
    if reason is None:
        return ApprovalDecision(allowed=True, reason="approved")
    append(
        str(audit_log),
        {
            "action": "approval.denied",
            "verdict": "RED",
            "evidence_id": evidence_id,
            "reason": reason,
            "approver_id": approver_id,
        },
    )
    return ApprovalDecision(allowed=False, reason=reason)


def _consume_once(
    token: str | None,
    evidence_id: str,
    input_sha256: str,
    approver_id: str,
    database: Path,
    now: float,
) -> str | None:
    if not isinstance(token, str) or not token:
        return "approval token is missing"
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        return "evidence id is missing"
    if not _is_sha256_digest(input_sha256):
        return "input digest must be a lowercase SHA-256 hex digest"
    if not isinstance(approver_id, str) or not approver_id.strip():
        return "approver identity is missing"
    if not database.exists():
        return "approval token is unknown"

    with sqlite3.connect(database, timeout=5, isolation_level=None) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _create_table(connection)
        _migrate_columns(connection)
        row = connection.execute(
            "SELECT evidence_id, input_sha256, approver_id, expires_at, used_at "
            "FROM approvals WHERE token = ?",
            (_token_digest(token),),
        ).fetchone()
        if row is None:
            connection.rollback()
            return "approval token is unknown"
        stored_evidence, stored_input, stored_approver, expires_at, used_at = row
        if stored_input is None or stored_approver is None:
            connection.rollback()
            return "approval token is unknown"
        if (stored_evidence, stored_input, stored_approver) != (
            evidence_id, input_sha256, approver_id
        ):
            connection.rollback()
            return "approval token binding does not match request"
        if now >= expires_at:
            connection.rollback()
            return "approval token expired"
        if used_at is not None:
            connection.rollback()
            return "approval token already used"
        connection.execute(
            "UPDATE approvals SET used_at = ? WHERE token = ? AND used_at IS NULL",
            (now, _token_digest(token)),
        )
        connection.commit()
    return None


def _create_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS approvals ("
        "token TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, "
        "expires_at REAL NOT NULL, used_at REAL)"
    )


def _migrate_columns(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(approvals)")}
    if "input_sha256" not in columns:
        connection.execute("ALTER TABLE approvals ADD COLUMN input_sha256 TEXT")
    if "approver_id" not in columns:
        connection.execute("ALTER TABLE approvals ADD COLUMN approver_id TEXT")


def _validate_binding(evidence_id: str, input_sha256: str, approver_id: str) -> None:
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ApprovalError("evidence id must be a non-empty string")
    if not _is_sha256_digest(input_sha256):
        raise ApprovalError("input digest must be a lowercase SHA-256 hex digest")
    if not isinstance(approver_id, str) or not approver_id.strip():
        raise ApprovalError("approver identity must be a non-empty string")


def _is_sha256_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        character in "0123456789abcdef" for character in value
    )


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _timestamp(now: datetime | None) -> float:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).timestamp()
