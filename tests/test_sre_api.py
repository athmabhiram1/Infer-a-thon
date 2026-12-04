from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
import yaml

from src.api.main import app


def ca_bundle() -> str:
    now = datetime.now(timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "guard-svc.default.svc")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=90))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("guard-svc.default.svc")]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return base64.b64encode(certificate.public_bytes(serialization.Encoding.PEM)).decode()


def test_sre_check_approval_and_regate_require_matching_single_use_token(
    tmp_path, monkeypatch
) -> None:
    from src.sre import api as sre_api

    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "builder-service")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "human-reviewer")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")
    client = TestClient(app)
    webhook = {
        "apiVersion": "admissionregistration.k8s.io/v1",
        "kind": "ValidatingWebhookConfiguration",
        "metadata": {"name": "guard"},
        "webhooks": [{
            "name": "guard.example.test",
            "failurePolicy": "Fail",
            "clientConfig": {
                "service": {"name": "guard-svc", "namespace": "default"},
                "caBundle": ca_bundle(),
            },
            "rules": [{"apiGroups": [""], "resources": ["pods"]}],
        }],
    }
    payload = {
        "webhook_yaml": yaml.safe_dump(webhook),
        "services_yaml": "items: []",
        "endpointslices_yaml": "items: []",
    }
    checked = client.post("/sre/check", json=payload)
    assert checked.status_code == 200
    evidence_id = checked.json()["evidence_id"]
    assert checked.json()["findings"][0]["verdict"] == "RED"

    issued = client.post(
        "/sre/approve",
        json={"evidence_id": evidence_id, "approved": True},
        headers={
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )
    token = issued.json()["approval_token"]
    duplicate_issue = client.post(
        "/sre/approve",
        json={"evidence_id": evidence_id, "approved": True},
        headers={
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )
    assert duplicate_issue.status_code == 409
    with (tmp_path / "audit.jsonl").open(encoding="utf-8") as handle:
        audit_rows = [json.loads(line) for line in handle]
    assert any(
        row["entry"]["action"] == "approval.denied"
        and row["entry"]["verdict"] == "RED"
        for row in audit_rows
    )
    regate_payload = {
        **payload,
        "evidence_id": evidence_id,
    }
    regated = client.post(
        "/sre/re-gate",
        json=regate_payload,
        headers={
            "X-Approval-Token": token,
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )
    replay = client.post(
        "/sre/re-gate",
        json=regate_payload,
        headers={
            "X-Approval-Token": token,
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )
    assert regated.status_code == 200
    assert regated.json()["verdict"] == "RED"
    assert replay.status_code == 403
    assert token not in (tmp_path / "audit.jsonl").read_text(encoding="utf-8")


def test_approval_rejects_evidence_not_recorded_by_sre_check(tmp_path, monkeypatch) -> None:
    from src.sre import api as sre_api

    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "builder-service")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "human-reviewer")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")
    response = TestClient(app).post(
        "/sre/approve",
        json={"evidence_id": "ev_not_checked", "approved": True},
        headers={
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )
    assert response.status_code == 409
    assert "approval_token" not in response.json()
    with (tmp_path / "audit.jsonl").open(encoding="utf-8") as handle:
        denial = json.loads(next(handle))["entry"]
    assert denial["action"] == "approval.denied"
    assert denial["verdict"] == "RED"


def test_approval_is_denied_without_authenticated_distinct_reviewer(tmp_path, monkeypatch) -> None:
    from src.sre import api as sre_api

    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "same-person")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "same-person")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")

    response = TestClient(app).post(
        "/sre/approve",
        json={"evidence_id": "ev_not_checked", "approved": True},
        headers={
            "X-Approver-ID": "same-person",
            "X-Approver-Token": "approval-secret-for-test",
        },
    )

    assert response.status_code == 403


def test_approval_requires_configured_reviewer_credential(tmp_path, monkeypatch) -> None:
    from src.sre import api as sre_api

    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "builder-service")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "human-reviewer")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")

    response = TestClient(app).post(
        "/sre/approve",
        json={"evidence_id": "ev_any", "approved": True},
        headers={
            "X-Approver-ID": "human-reviewer",
            "X-Approver-Token": "wrong-secret",
        },
    )

    assert response.status_code == 403
    assert "approval_token" not in response.json()


def test_all_skipped_webhooks_are_parked_not_green() -> None:
    from src.sre.api import _overall_verdict

    assert _overall_verdict([]) == "PARK"
    assert _overall_verdict([{"verdict": "SKIP"}]) == "PARK"
