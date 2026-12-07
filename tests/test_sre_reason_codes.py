"""Regression tests for machine-readable SRE webhook reason codes.

Every fixture is built in-test (no hardcoded evidence IDs or timestamps).
Human `reasons` strings are asserted byte-identical; `reason_codes` carries
the machine-readable cause: SERVICE_NOT_FOUND, NO_READY_ENDPOINTS,
INVALID_CA_BUNDLE.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from src.api.main import app
from src.sre.dangling import analyze_webhooks

HOST = "guard-svc.default.svc"
BACKEND_REASON = "service default/guard-svc has no ready EndpointSlice address"
EMPTY_CA_REASON = "caBundle is empty"
UNDECODABLE_CA_REASON = "caBundle is not PEM-decodable"
BAD_CA_REASON = "caBundle certificate is expired, too near expiry, or lacks the service SAN"

AUTH = {"X-Approver-ID": "human-reviewer", "X-Approver-Token": "approval-secret-for-test"}


def _certificate_pem(san: str, not_before: datetime, not_after: datetime) -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, san)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    return certificate.public_bytes(serialization.Encoding.PEM)


@pytest.fixture(scope="module")
def bundles() -> dict[str, str]:
    now = datetime.now(timezone.utc)
    far_past = now - timedelta(days=3650)
    far_future = now + timedelta(days=3650)
    pem = _certificate_pem(HOST, far_past, far_future)
    return {
        # base64-of-PEM, the encoding the demo fixture uses.
        "valid": base64.b64encode(pem).decode("ascii"),
        # Raw PEM, the other encoding _check_ca_bundle accepts.
        "valid_pem": pem.decode("ascii"),
        "wrong_san": base64.b64encode(
            _certificate_pem("other.default.svc", far_past, far_future)
        ).decode("ascii"),
        "expired": base64.b64encode(
            _certificate_pem(HOST, far_past, now - timedelta(days=1))
        ).decode("ascii"),
        # Inside the 30-day READY_CERT_WINDOW: must still fail closed.
        "near_expiry": base64.b64encode(
            _certificate_pem(HOST, far_past, now + timedelta(days=5))
        ).decode("ascii"),
    }


def _webhook_yaml(ca_bundle: str, failure_policy: str = "Fail") -> str:
    return yaml.safe_dump({
        "apiVersion": "admissionregistration.k8s.io/v1",
        "kind": "ValidatingWebhookConfiguration",
        "metadata": {"name": "guard-webhook"},
        "webhooks": [{
            "name": "guard.example.test",
            "failurePolicy": failure_policy,
            "clientConfig": {
                "service": {"name": "guard-svc", "namespace": "default"},
                "caBundle": ca_bundle,
            },
            "rules": [{"apiGroups": [""], "resources": ["pods"]}],
        }],
    })


def _services_yaml() -> str:
    return yaml.safe_dump({"items": [{
        "kind": "Service",
        "metadata": {"namespace": "default", "name": "guard-svc"},
        "spec": {},
    }]})


def _slices_yaml(ready: bool = True) -> str:
    return yaml.safe_dump({"items": [{
        "kind": "EndpointSlice",
        "metadata": {
            "namespace": "default",
            "labels": {"kubernetes.io/service-name": "guard-svc"},
        },
        "endpoints": [{"addresses": ["10.0.0.8"], "conditions": {"ready": ready}}],
    }]})


EMPTY = "items: []"


def test_healthy_webhook_is_green_without_codes(bundles: dict[str, str]) -> None:
    for bundle in (bundles["valid"], bundles["valid_pem"]):
        findings = analyze_webhooks(
            _webhook_yaml(bundle), _services_yaml(), _slices_yaml(), own_namespace="default"
        )
        assert findings[0]["verdict"] == "GREEN"
        assert findings[0]["missing_backend"] is False
        assert findings[0]["cert_ok"] is True
        assert findings[0]["reasons"] == []
        assert findings[0]["reason_codes"] == []


def test_missing_service_is_red_with_service_not_found(bundles: dict[str, str]) -> None:
    finding = analyze_webhooks(
        _webhook_yaml(bundles["valid"]), EMPTY, EMPTY, own_namespace="default"
    )[0]
    assert finding["verdict"] == "RED"
    assert finding["missing_backend"] is True
    assert finding["reasons"] == [BACKEND_REASON]
    assert finding["reason_codes"] == ["SERVICE_NOT_FOUND"]


def test_service_without_ready_endpoints_is_red_with_no_ready_endpoints(
    bundles: dict[str, str],
) -> None:
    for services, slices in (
        (_services_yaml(), EMPTY),
        (_services_yaml(), _slices_yaml(ready=False)),
    ):
        finding = analyze_webhooks(
            _webhook_yaml(bundles["valid"]), services, slices, own_namespace="default"
        )[0]
        assert finding["verdict"] == "RED"
        assert finding["missing_backend"] is True
        # Same human message as a missing Service; the code tells them apart.
        assert finding["reasons"] == [BACKEND_REASON]
        assert finding["reason_codes"] == ["NO_READY_ENDPOINTS"]


def test_service_without_ready_endpoints_and_ignore_policy_is_yellow(
    bundles: dict[str, str],
) -> None:
    finding = analyze_webhooks(
        _webhook_yaml(bundles["valid"], failure_policy="Ignore"),
        _services_yaml(),
        EMPTY,
        own_namespace="default",
    )[0]
    assert finding["verdict"] == "YELLOW"
    assert finding["reason_codes"] == ["NO_READY_ENDPOINTS"]


def test_invalid_ca_bundle_is_red_with_invalid_ca_bundle(bundles: dict[str, str]) -> None:
    cases = [
        ("", [EMPTY_CA_REASON]),
        ("not-base64!!!", [UNDECODABLE_CA_REASON]),
        (bundles["wrong_san"], [BAD_CA_REASON]),
        (bundles["expired"], [BAD_CA_REASON]),
        (bundles["near_expiry"], [BAD_CA_REASON]),
    ]
    for bundle, expected_reasons in cases:
        finding = analyze_webhooks(
            _webhook_yaml(bundle), _services_yaml(), _slices_yaml(), own_namespace="default"
        )[0]
        assert finding["verdict"] == "RED"
        assert finding["cert_ok"] is False
        assert finding["reasons"] == expected_reasons
        assert finding["reason_codes"] == ["INVALID_CA_BUNDLE"]


def test_missing_service_with_bad_ca_carries_both_codes(bundles: dict[str, str]) -> None:
    finding = analyze_webhooks(
        _webhook_yaml(""), EMPTY, EMPTY, own_namespace="default"
    )[0]
    assert finding["verdict"] == "RED"
    assert finding["reasons"] == [BACKEND_REASON, EMPTY_CA_REASON]
    assert finding["reason_codes"] == ["SERVICE_NOT_FOUND", "INVALID_CA_BUNDLE"]


def test_skipped_and_parse_error_findings_carry_empty_codes(
    bundles: dict[str, str],
) -> None:
    document = yaml.safe_load(_webhook_yaml(bundles["valid"]))
    document["webhooks"][0]["namespaceSelector"] = {
        "matchExpressions": [{
            "key": "kubernetes.io/metadata.name",
            "operator": "NotIn",
            "values": ["kube-system", "default"],
        }]
    }
    skipped = analyze_webhooks(
        yaml.safe_dump(document), EMPTY, EMPTY, own_namespace="default"
    )[0]
    assert skipped["verdict"] == "SKIP"
    assert skipped["reason_codes"] == []

    broken = analyze_webhooks("webhooks: [", EMPTY, EMPTY)[0]
    assert broken["verdict"] == "RED"
    assert broken["parse_error"]
    assert broken["reason_codes"] == []


def test_sre_path_makes_no_cluster_contact(bundles: dict[str, str]) -> None:
    import re

    for module in ("src/sre/dangling.py", "src/sre/api.py"):
        source = Path(module).read_text(encoding="utf-8")
        imported = " ".join(
            line for line in source.splitlines()
            if re.match(r"\s*(import|from)\s+", line)
        ).lower()
        for forbidden in (
            "socket",
            "kubernetes",
            "kubectl",
            "urllib",
            "http.client",
            "httpx",
            "requests",
        ):
            assert forbidden not in imported, f"{module} must not import {forbidden}"
    import socket as socket_module

    real_connect = socket_module.socket.connect

    def _refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("SRE check attempted a socket connection")

    socket_module.socket.connect = _refuse  # type: ignore[method-assign]
    try:
        findings = analyze_webhooks(
            _webhook_yaml(bundles["valid"]), _services_yaml(), _slices_yaml(),
            own_namespace="default",
        )
    finally:
        socket_module.socket.connect = real_connect
    assert findings[0]["verdict"] == "GREEN"


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from src.sre import api as sre_api

    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "builder-service")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "human-reviewer")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")
    return TestClient(app)


def test_check_reports_codes_and_dry_run_never_applies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bundles: dict[str, str]
) -> None:
    client = _client(tmp_path, monkeypatch)
    payload = {
        "webhook_yaml": _webhook_yaml(bundles["valid"]),
        "services_yaml": EMPTY,
        "endpointslices_yaml": EMPTY,
    }
    response = client.post("/sre/check", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "RED"
    assert body["findings"][0]["reason_codes"] == ["SERVICE_NOT_FOUND"]
    assert body["dry_run"]["applied"] is False
    assert all(action.get("applied", False) is False for action in body["dry_run"]["actions"])

    fixed = {**payload, "services_yaml": _services_yaml(), "endpointslices_yaml": _slices_yaml()}
    green = client.post("/sre/check", json=fixed)
    assert green.json()["dry_run"] == {"applied": False, "actions": []}

    entries = [
        json.loads(line)["entry"]
        for line in (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    checks = [entry for entry in entries if entry["action"] == "sre.check"]
    assert checks[0]["findings"][0]["reason_codes"] == ["SERVICE_NOT_FOUND"]
    assert checks[0]["findings"][0]["reasons"] == [BACKEND_REASON]


def test_approval_never_flips_result_regate_reruns_submitted_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bundles: dict[str, str]
) -> None:
    from src.sre import api as sre_api

    client = _client(tmp_path, monkeypatch)
    broken = {
        "webhook_yaml": _webhook_yaml(bundles["valid"]),
        "services_yaml": EMPTY,
        "endpointslices_yaml": EMPTY,
    }
    checked = client.post("/sre/check", json=broken)
    assert checked.json()["verdict"] == "RED"
    evidence_id = checked.json()["evidence_id"]

    approved = client.post(
        "/sre/approve", json={"evidence_id": evidence_id, "approved": True}, headers=AUTH
    )
    assert approved.status_code == 200
    token = approved.json()["approval_token"]

    # The token is bound to the exact checked bytes: blessing different YAML fails.
    fixed = {
        **broken,
        "services_yaml": _services_yaml(),
        "endpointslices_yaml": _slices_yaml(),
        "evidence_id": evidence_id,
    }
    assert (
        client.post(
            "/sre/re-gate",
            json=fixed,
            headers={**AUTH, "X-Approval-Token": token},
        ).status_code
        == 403
    )

    # Re-gate re-runs analyze_webhooks on the submitted YAML (no cached verdict).
    seen: list[dict[str, str]] = []
    real_analyze = sre_api.analyze_webhooks

    def _spy(webhook_yaml: str, services_yaml: str, endpointslices_yaml: str, **kwargs):  # type: ignore[no-untyped-def]
        seen.append({
            "webhook_yaml": webhook_yaml,
            "services_yaml": services_yaml,
            "endpointslices_yaml": endpointslices_yaml,
        })
        return real_analyze(webhook_yaml, services_yaml, endpointslices_yaml, **kwargs)

    monkeypatch.setattr(sre_api, "analyze_webhooks", _spy)
    regated = client.post(
        "/sre/re-gate",
        json={**broken, "evidence_id": evidence_id},
        headers={**AUTH, "X-Approval-Token": token},
    )
    assert regated.status_code == 200
    assert seen and seen[0]["services_yaml"] == EMPTY
    # Approval alone changed nothing: same input still RED, same evidence.
    assert regated.json()["verdict"] == "RED"
    assert regated.json()["evidence_id"] == evidence_id
    assert regated.json()["findings"][0]["reason_codes"] == ["SERVICE_NOT_FOUND"]

    # Fresh input gets a fresh verdict through a fresh check: GREEN, new evidence.
    fresh = client.post("/sre/check", json={
        "webhook_yaml": fixed["webhook_yaml"],
        "services_yaml": fixed["services_yaml"],
        "endpointslices_yaml": fixed["endpointslices_yaml"],
    })
    assert fresh.json()["verdict"] == "GREEN"
    assert fresh.json()["evidence_id"] != evidence_id
