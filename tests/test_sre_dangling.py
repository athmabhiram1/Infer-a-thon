from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone

import pytest
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from src.sre.dangling import analyze_webhooks


NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)


def make_ca_bundle(san: str, not_after: datetime) -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, san)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(NOW - timedelta(days=1))
        .not_valid_after(not_after)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = certificate.public_bytes(serialization.Encoding.PEM)
    return base64.b64encode(pem).decode("ascii")


def webhook_yaml(ca_bundle: str, failure_policy: str = "Fail", extra: str = "") -> str:
    document = {
        "apiVersion": "admissionregistration.k8s.io/v1",
        "kind": "ValidatingWebhookConfiguration",
        "metadata": {"name": "guard"},
        "webhooks": [{
            "name": "guard.example.test",
            "failurePolicy": failure_policy,
            "clientConfig": {
                "service": {"name": "guard-svc", "namespace": "default"},
                "caBundle": ca_bundle,
            },
            "rules": [{"apiGroups": [""], "resources": ["pods"]}],
        }],
    }
    parsed = yaml.safe_load(yaml.safe_dump(document))
    if extra:
        parsed["webhooks"][0].update(yaml.safe_load(extra))
    return yaml.safe_dump(parsed)


def services_yaml(*, publish_not_ready: bool = False) -> str:
    return yaml.safe_dump({"items": [{
        "kind": "Service",
        "metadata": {"namespace": "default", "name": "guard-svc"},
        "spec": {"publishNotReadyAddresses": publish_not_ready},
    }]})


def endpointslices_yaml(ready: bool | None = True, terminating: bool = False) -> str:
    return yaml.safe_dump({"items": [{
        "kind": "EndpointSlice",
        "metadata": {"labels": {"kubernetes.io/service-name": "guard-svc"}},
        "endpoints": [{
            "addresses": ["10.0.0.8"],
            "conditions": {"ready": ready, "terminating": terminating},
        }],
    }]})


@pytest.fixture(scope="module")
def valid_bundle() -> str:
    return make_ca_bundle("guard-svc.default.svc", NOW + timedelta(days=90))


def analyze(webhook: str, services: str, endpoints: str) -> list[dict]:
    return analyze_webhooks(
        webhook,
        services,
        endpoints,
        now=NOW,
        own_namespace="default",
    )


def test_ready_service_and_valid_certificate_are_green(valid_bundle: str) -> None:
    findings = analyze(webhook_yaml(valid_bundle), services_yaml(), endpointslices_yaml())
    assert findings[0]["verdict"] == "GREEN"
    assert findings[0]["missing_backend"] is False
    assert findings[0]["cert_ok"] is True


def test_missing_service_with_fail_policy_is_red(valid_bundle: str) -> None:
    finding = analyze(webhook_yaml(valid_bundle), "items: []", "items: []")[0]
    assert finding["verdict"] == "RED"
    assert finding["missing_backend"] is True
    assert finding["failure_policy"] == "Fail"


def test_missing_service_with_ignore_policy_is_yellow(valid_bundle: str) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle, failure_policy="Ignore"), "items: []", "items: []"
    )[0]
    assert finding["verdict"] == "YELLOW"


def test_unready_endpoint_slice_is_missing_backend(valid_bundle: str) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle), services_yaml(), endpointslices_yaml(ready=False)
    )[0]
    assert finding["verdict"] == "RED"
    assert finding["missing_backend"] is True


def test_publish_not_ready_service_counts_nonterminating_address(valid_bundle: str) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle),
        services_yaml(publish_not_ready=True),
        endpointslices_yaml(ready=False),
    )[0]
    assert finding["verdict"] == "GREEN"


def test_terminating_endpoint_never_counts_as_ready(valid_bundle: str) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle),
        services_yaml(publish_not_ready=True),
        endpointslices_yaml(ready=True, terminating=True),
    )[0]
    assert finding["missing_backend"] is True


def test_expired_or_wrong_san_certificate_fails_closed() -> None:
    expired = make_ca_bundle("guard-svc.default.svc", NOW + timedelta(days=29))
    wrong_san = make_ca_bundle("other.default.svc", NOW + timedelta(days=90))
    for bundle in (expired, wrong_san, "not-base64"):
        finding = analyze(webhook_yaml(bundle), services_yaml(), endpointslices_yaml())[0]
        assert finding["verdict"] == "RED"
        assert finding["cert_ok"] is False


def test_parse_error_is_red() -> None:
    finding = analyze("webhooks: [", "items: []", "items: []")[0]
    assert finding["verdict"] == "RED"
    assert finding["parse_error"]


def test_malformed_nested_inventory_shape_is_red_not_an_exception(
    valid_bundle: str,
) -> None:
    malformed_services = "items: [{metadata: [not, a, mapping]}]"
    finding = analyze(webhook_yaml(valid_bundle), malformed_services, "items: []")[0]
    assert finding["verdict"] == "RED"
    assert finding["parse_error"]


@pytest.mark.parametrize(
    ("services", "endpoints"),
    [
        (
            "items: [{metadata: {namespace: default, name: [bad]}, spec: {}}]",
            endpointslices_yaml(),
        ),
        (
            services_yaml(),
            "items: [{metadata: {namespace: [bad], labels: {'kubernetes.io/service-name': guard-svc}}, endpoints: []}]",
        ),
    ],
)
def test_malformed_inventory_join_keys_are_parse_errors_even_with_ignore_policy(
    valid_bundle: str, services: str, endpoints: str
) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle, failure_policy="Ignore"), services, endpoints
    )[0]
    assert finding["verdict"] == "RED"
    assert finding["parse_error"]


def test_invalid_namespace_selector_is_reported_as_parse_error(
    valid_bundle: str,
) -> None:
    finding = analyze(
        webhook_yaml(valid_bundle, extra="namespaceSelector: malformed"),
        services_yaml(),
        endpointslices_yaml(),
    )[0]
    assert finding["verdict"] == "RED"
    assert finding["parse_error"]


def test_missing_service_and_url_is_not_excluded_as_external(
    valid_bundle: str,
) -> None:
    document = yaml.safe_load(webhook_yaml(valid_bundle))
    document["webhooks"][0]["clientConfig"].pop("service")
    finding = analyze(yaml.safe_dump(document), services_yaml(), endpointslices_yaml())[0]
    assert finding["verdict"] == "RED"
    assert finding["parse_error"]


def test_namespace_selector_excluding_system_and_own_namespace_is_skipped(
    valid_bundle: str,
) -> None:
    selector = "namespaceSelector: {matchExpressions: [{key: kubernetes.io/metadata.name, operator: NotIn, values: [kube-system, default]}]}"
    finding = analyze(
        webhook_yaml(valid_bundle, extra=selector), "items: []", "items: []"
    )[0]
    assert finding["excluded"] is True
    assert finding["verdict"] == "SKIP"


@pytest.mark.parametrize(
    ("api_group", "resource"),
    [("authentication.k8s.io", "tokenreviews"), ("authorization.k8s.io", "subjectaccessreviews")],
)
def test_virtual_review_resources_are_excluded(
    valid_bundle: str, api_group: str, resource: str
) -> None:
    document = yaml.safe_load(webhook_yaml(valid_bundle))
    document["webhooks"][0]["rules"] = [{"apiGroups": [api_group], "resources": [resource]}]
    finding = analyze(yaml.safe_dump(document), "items: []", "items: []")[0]
    assert finding["excluded"] is True
    assert finding["verdict"] == "SKIP"
