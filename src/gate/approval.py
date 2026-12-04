"""Durable, evidence-bound, single-use approval tokens."""
from __future__ import annotations

import hashlib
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
    database: str | Path = DEFAULT_APPROVAL_DB,
    *,
    now: datetime | None = None,
) -> str:
    """Issue the plan's SHA-256 evidence token for one 120-second execution."""
    _validate_evidence_id(evidence_id)
    issued_at = _timestamp(now)
    token = hashlib.sha256(evidence_id.encode("utf-8")).hexdigest()
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=5) as connection:
        _create_table(connection)
        try:
            connection.execute(
                "INSERT INTO approvals(token, evidence_id, expires_at, used_at) VALUES (?, ?, ?, NULL)",
                (token, evidence_id, issued_at + APPROVAL_TTL_SECONDS),
            )
        except sqlite3.IntegrityError as exc:
            raise ApprovalError("an approval was already issued for this evidence") from exc
    return token


def consume_approval(
    token: str | None,
    evidence_id: str,
    database: str | Path = DEFAULT_APPROVAL_DB,
    audit_log: str | Path = DEFAULT_AUDIT_LOG,
    *,
    now: datetime | None = None,
) -> ApprovalDecision:
    """Atomically consume a token; every denial is written to the WORM ledger."""
    reason = _consume_once(token, evidence_id, Path(database), _timestamp(now))
    if reason is None:
        return ApprovalDecision(allowed=True, reason="approved")
    append(
        str(audit_log),
        {
            "action": "approval.denied",
            "verdict": "RED",
            "evidence_id": evidence_id,
            "reason": reason,
        },
    )
    return ApprovalDecision(allowed=False, reason=reason)


def _consume_once(
    token: str | None, evidence_id: str, database: Path, now: float
) -> str | None:
    if not isinstance(token, str) or not token:
        return "approval token is missing"
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        return "evidence id is missing"
    if not database.exists():
        return "approval token is unknown"

    with sqlite3.connect(database, timeout=5, isolation_level=None) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _create_table(connection)
        row = connection.execute(
            "SELECT evidence_id, expires_at, used_at FROM approvals WHERE token = ?",
            (token,),
        ).fetchone()
        if row is None:
            connection.rollback()
            return "approval token is unknown"
        stored_evidence, expires_at, used_at = row
        if stored_evidence != evidence_id:
            connection.rollback()
            return "approval token does not match evidence"
        if now >= expires_at:
            connection.rollback()
            return "approval token expired"
        if used_at is not None:
            connection.rollback()
            return "approval token already used"

        connection.execute(
            "UPDATE approvals SET used_at = ? WHERE token = ? AND used_at IS NULL",
            (now, token),
        )
        connection.commit()
    return None


def _create_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS approvals ("
        "token TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, "
        "expires_at REAL NOT NULL, used_at REAL)"
    )


def _validate_evidence_id(evidence_id: str) -> None:
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ApprovalError("evidence id must be a non-empty string")


def _timestamp(now: datetime | None) -> float:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).timestamp()
