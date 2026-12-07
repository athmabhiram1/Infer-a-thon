"""HTTP routes for read-only SRE analysis and approved re-gating."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from src.gate.approval import (
    APPROVAL_TTL_SECONDS,
    ApprovalError,
    consume_approval,
    issue_approval,
)
from src.ledger.worm import append, read_records, verify as verify_worm
from src.sre.dangling import analyze_webhooks


router = APIRouter(prefix="/sre", tags=["sre"])
APPROVAL_DB = Path(os.environ.get("BATONGATE_APPROVAL_DB", "ledger/approvals.sqlite3"))
AUDIT_LOG = Path(os.environ.get("BATONGATE_AUDIT_LOG", "ledger/audit.jsonl"))
OWN_NAMESPACE = os.environ.get("BATONGATE_NAMESPACE", "default")
BUILDER_ID = os.environ.get("BATONGATE_BUILDER_ID")
APPROVER_ID = os.environ.get("BATONGATE_APPROVER_ID")
APPROVER_TOKEN = os.environ.get("BATONGATE_APPROVER_TOKEN")


class SRECheckRequest(BaseModel):
    webhook_yaml: str = Field(min_length=1)
    services_yaml: str = Field(min_length=1)
    endpointslices_yaml: str = Field(min_length=1)


class ApprovalRequest(BaseModel):
    evidence_id: str = Field(min_length=1)
    approved: bool


class SREReGateRequest(SRECheckRequest):
    evidence_id: str = Field(min_length=1)


@router.post("/check")
def check_sre(request: SRECheckRequest, response: Response) -> dict[str, Any]:
    findings = _findings(request)
    verdict = _overall_verdict(findings)
    evidence_id = _evidence_id(request)
    response.headers["X-BatonGate-Route"] = "sre"
    append(
        str(AUDIT_LOG),
        {
            "action": "sre.check",
            "verdict": verdict,
            "evidence_id": evidence_id,
            "input_sha256": _input_digest(request),
            "builder_id": BUILDER_ID,
            "findings": _finding_summary(findings),
        },
    )
    return {
        "evidence_id": evidence_id,
        "verdict": verdict,
        "findings": findings,
        "dry_run": _dry_run(findings),
    }


@router.post("/approve")
def approve_sre(
    request: ApprovalRequest,
    response: Response,
    approver_id: str | None = Header(default=None, alias="X-Approver-ID"),
    approver_token: str | None = Header(default=None, alias="X-Approver-Token"),
) -> dict[str, Any]:
    _require_distinct_approver(request.evidence_id, approver_id, approver_token)
    if not request.approved:
        append(
            str(AUDIT_LOG),
            {
                "action": "approval.denied",
                "verdict": "RED",
                "evidence_id": request.evidence_id,
                "reason": "human approval declined",
                "approver_id": approver_id,
            },
        )
        raise HTTPException(status_code=403, detail="approval declined")
    check_record = _approvable_check(request.evidence_id)
    if check_record is None:
        append(
            str(AUDIT_LOG),
            {
                "action": "approval.denied",
                "verdict": "RED",
                "evidence_id": request.evidence_id,
                "reason": "no verified RED or YELLOW SRE check for evidence",
                "approver_id": approver_id,
            },
        )
        raise HTTPException(status_code=409, detail="evidence is not an approvable SRE check")
    try:
        token = issue_approval(
            request.evidence_id,
            check_record["input_sha256"],
            approver_id or "",
            APPROVAL_DB,
        )
    except ApprovalError as exc:
        append(
            str(AUDIT_LOG),
            {
                "action": "approval.denied",
                "verdict": "RED",
                "evidence_id": request.evidence_id,
                "reason": f"approval issuance denied: {exc}",
                "approver_id": approver_id,
            },
        )
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    # Audit the grant (never the token or its digest) before the token is released.
    append(
        str(AUDIT_LOG),
        {
            "action": "approval.granted",
            "evidence_id": request.evidence_id,
            "approver_id": approver_id,
            "builder_id": BUILDER_ID,
            "ttl_seconds": APPROVAL_TTL_SECONDS,
            "expires_at": datetime.fromtimestamp(
                time.time() + APPROVAL_TTL_SECONDS, timezone.utc
            ).isoformat(),
        },
    )
    response.headers["X-BatonGate-Route"] = "sre-approval"
    response.headers["X-Approval-Token"] = token
    return {
        "evidence_id": request.evidence_id,
        "approver_id": approver_id,
        "approval_token": token,
        "expires_in_seconds": APPROVAL_TTL_SECONDS,
    }


@router.post("/re-gate")
def regate_sre(
    request: SREReGateRequest,
    response: Response,
    approval_token: str | None = Header(default=None, alias="X-Approval-Token"),
    approver_id: str | None = Header(default=None, alias="X-Approver-ID"),
    approver_token: str | None = Header(default=None, alias="X-Approver-Token"),
) -> dict[str, Any]:
    _require_distinct_approver(request.evidence_id, approver_id, approver_token)
    decision = consume_approval(
        approval_token,
        request.evidence_id,
        _input_digest(request),
        approver_id or "",
        APPROVAL_DB,
        AUDIT_LOG,
    )
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)

    findings = _findings(request)
    verdict = _overall_verdict(findings)
    response.headers["X-BatonGate-Route"] = "sre-regate"
    append(
        str(AUDIT_LOG),
        {
            "action": "sre.re-gate",
            "verdict": verdict,
            "evidence_id": request.evidence_id,
            "input_sha256": _input_digest(request),
            "approver_id": approver_id,
            "findings": _finding_summary(findings),
        },
    )
    return {"evidence_id": request.evidence_id, "verdict": verdict, "findings": findings}


def _findings(request: SRECheckRequest) -> list[dict[str, Any]]:
    return analyze_webhooks(
        request.webhook_yaml,
        request.services_yaml,
        request.endpointslices_yaml,
        own_namespace=OWN_NAMESPACE,
    )


def _finding_summary(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ledger-safe per-finding record: every individual failure reason and code."""
    return [
        {
            "webhook": finding.get("webhook"),
            "verdict": finding.get("verdict"),
            "reasons": finding.get("reasons"),
            "reason_codes": finding.get("reason_codes"),
        }
        for finding in findings
    ]


def _overall_verdict(findings: list[dict[str, Any]]) -> str:
    verdicts = {finding.get("verdict") for finding in findings}
    if not verdicts or verdicts.issubset({"SKIP"}):
        return "PARK"
    if "RED" in verdicts:
        return "RED"
    if "YELLOW" in verdicts:
        return "YELLOW"
    if verdicts.issubset({"GREEN", "SKIP"}):
        return "GREEN"
    return "PARK"


def _require_distinct_approver(
    evidence_id: str,
    approver_id: str | None,
    approver_token: str | None,
) -> None:
    reason = None
    if not BUILDER_ID or not APPROVER_ID or not APPROVER_TOKEN:
        reason = "approval identities and credential are not configured"
    elif BUILDER_ID == APPROVER_ID:
        reason = "builder and reviewer must be different identities"
    elif approver_id != APPROVER_ID or not hmac.compare_digest(
        approver_token or "", APPROVER_TOKEN
    ):
        reason = "reviewer authentication failed"
    if reason is None:
        return
    append(
        str(AUDIT_LOG),
        {
            "action": "approval.denied",
            "verdict": "RED",
            "evidence_id": evidence_id,
            "reason": reason,
            "approver_id": approver_id,
        },
    )
    status_code = 503 if "not configured" in reason else 403
    raise HTTPException(status_code=status_code, detail=reason)


def _dry_run(findings: list[dict[str, Any]]) -> dict[str, Any]:
    missing = [finding for finding in findings if finding.get("missing_backend")]
    actions = []
    if missing:
        actions = [
            {"action": "set_failurePolicy", "value": "Ignore"},
            {"action": "remove_webhook_after_replacement", "applied": False},
        ]
    return {"applied": False, "actions": actions}


def _input_digest(request: SRECheckRequest) -> str:
    value = "\0".join(
        (request.webhook_yaml, request.services_yaml, request.endpointslices_yaml)
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _evidence_id(request: SRECheckRequest) -> str:
    return f"ev_sre_{_input_digest(request)[:16]}"


def _approvable_check(evidence_id: str) -> dict[str, Any] | None:
    ledger_path = str(AUDIT_LOG)
    if not verify_worm(ledger_path):
        return None
    try:
        matching_check: dict[str, Any] | None = None
        for record in read_records(ledger_path):
            entry = record.get("entry") or {}
            if entry.get("action") == "sre.check" and entry.get("evidence_id") == evidence_id:
                matching_check = entry
    except (json.JSONDecodeError, OSError, AttributeError):
        return None
    is_approvable = bool(
        matching_check
        and matching_check.get("verdict") in {"RED", "YELLOW"}
        and matching_check.get("builder_id")
        and matching_check.get("builder_id") != APPROVER_ID
    )
    return matching_check if is_approvable else None
