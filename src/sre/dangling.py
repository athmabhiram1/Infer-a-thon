"""Pure-Python admission webhook backend and certificate checks."""
from __future__ import annotations

import base64
import binascii
from datetime import datetime, timedelta, timezone
from typing import Any

import yaml
from cryptography import x509
from cryptography.x509.oid import ExtensionOID


MAX_INVENTORY_BYTES = 128 * 1024
SERVICE_NAME_LABEL = "kubernetes.io/service-name"
NAMESPACE_NAME_LABEL = "kubernetes.io/metadata.name"
VIRTUAL_RESOURCES = {"tokenreviews", "subjectaccessreviews"}
READY_CERT_WINDOW = timedelta(days=30)

# Machine-readable backend/CA failure codes. The human `reasons` strings stay
# byte-identical so UI/evidence/tests that assert them keep passing; these
# codes distinguish causes that share one `reasons` message.
SERVICE_NOT_FOUND = "SERVICE_NOT_FOUND"
NO_READY_ENDPOINTS = "NO_READY_ENDPOINTS"
INVALID_CA_BUNDLE = "INVALID_CA_BUNDLE"


def analyze_webhooks(
    webhook_yaml: str,
    services_yaml: str,
    endpointslices_yaml: str,
    *,
    now: datetime | None = None,
    own_namespace: str = "default",
) -> list[dict[str, Any]]:
    """Return deterministic findings; malformed or oversized input is RED."""
    try:
        documents = _load_yaml_objects(webhook_yaml, "webhook")
        services = _load_yaml_objects(services_yaml, "services")
        endpoint_slices = _load_yaml_objects(endpointslices_yaml, "EndpointSlices")
        hooks = _webhook_entries(documents)
    except ValueError as exc:
        return [_parse_error(str(exc))]
    if not hooks:
        return [_parse_error("no webhook entries found")]

    checked_at = _as_utc(now)
    service_index = _index_services(services)
    findings: list[dict[str, Any]] = []
    for hook, parent_name in hooks:
        findings.append(
            _analyze_one(
                hook,
                parent_name,
                service_index,
                endpoint_slices,
                checked_at,
                own_namespace,
            )
        )
    return findings


def _load_yaml_objects(content: str, label: str) -> list[dict[str, Any]]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError(f"{label} YAML is empty")
    if len(content.encode("utf-8")) > MAX_INVENTORY_BYTES:
        raise ValueError(f"{label} YAML exceeds {MAX_INVENTORY_BYTES} bytes")
    try:
        documents = list(yaml.safe_load_all(content))
    except Exception as exc:  # YAMLError, RecursionError, MemoryError: fail closed (RED)
        raise ValueError(f"{label} YAML is invalid") from exc

    objects: list[dict[str, Any]] = []
    for document in documents:
        if document is None:
            continue
        if not isinstance(document, dict):
            raise ValueError(f"{label} YAML entries must be mappings")
        items = document.get("items")
        if items is None:
            objects.append(document)
            continue
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError(f"{label} items must be mappings")
        objects.extend(items)
    for resource in objects:
        _validate_resource_shape(resource, label)
    return objects


def _validate_resource_shape(resource: dict[str, Any], label: str) -> None:
    metadata = resource.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError(f"{label} metadata must be a mapping")
    if label in {"services", "EndpointSlices"} and not isinstance(metadata, dict):
        raise ValueError(f"{label} metadata is required")
    if isinstance(metadata, dict):
        namespace = metadata.get("namespace")
        if namespace is not None and (
            not isinstance(namespace, str) or not namespace.strip()
        ):
            raise ValueError(f"{label} metadata.namespace must be a non-empty string")
        name = metadata.get("name")
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError(f"{label} metadata.name must be a non-empty string")
    if label == "services":
        if not isinstance(metadata.get("name"), str) or not metadata["name"].strip():
            raise ValueError("Service metadata.name is required")
        spec = resource.get("spec")
        if spec is not None and not isinstance(spec, dict):
            raise ValueError("services spec must be a mapping")
        publish_not_ready = (spec or {}).get("publishNotReadyAddresses")
        if publish_not_ready is not None and not isinstance(publish_not_ready, bool):
            raise ValueError("publishNotReadyAddresses must be boolean")
    if label == "EndpointSlices":
        labels = (metadata or {}).get("labels")
        endpoints = resource.get("endpoints")
        if labels is not None and not isinstance(labels, dict):
            raise ValueError("EndpointSlice labels must be a mapping")
        if isinstance(labels, dict):
            service_name = labels.get(SERVICE_NAME_LABEL)
            if service_name is not None and (
                not isinstance(service_name, str) or not service_name.strip()
            ):
                raise ValueError("EndpointSlice service-name label must be a non-empty string")
        if endpoints is not None and (
            not isinstance(endpoints, list)
            or any(not isinstance(endpoint, dict) for endpoint in endpoints)
        ):
            raise ValueError("EndpointSlice endpoints must be mappings")
        for endpoint in endpoints or []:
            addresses = endpoint.get("addresses")
            conditions = endpoint.get("conditions")
            if addresses is not None and (
                not isinstance(addresses, list)
                or any(not isinstance(address, str) for address in addresses)
            ):
                raise ValueError("EndpointSlice addresses must be strings")
            if conditions is not None and not isinstance(conditions, dict):
                raise ValueError("EndpointSlice conditions must be a mapping")
    if label == "webhook":
        _validate_webhook_resource(resource)


def _validate_webhook_resource(resource: dict[str, Any]) -> None:
    hooks = resource.get("webhooks")
    if hooks is None:
        return
    if not isinstance(hooks, list) or any(not isinstance(hook, dict) for hook in hooks):
        raise ValueError("webhook entries must be mappings")
    for hook in hooks:
        client_config = hook.get("clientConfig")
        if client_config is not None and not isinstance(client_config, dict):
            raise ValueError("webhook clientConfig must be a mapping")
        service = (client_config or {}).get("service")
        if service is not None and not isinstance(service, dict):
            raise ValueError("webhook service reference must be a mapping")
        selector = hook.get("namespaceSelector")
        if selector is not None:
            _validate_namespace_selector(selector)
        rules = hook.get("rules")
        if rules is not None and (
            not isinstance(rules, list)
            or any(not isinstance(rule, dict) for rule in rules)
        ):
            raise ValueError("webhook rules must be mappings")


def _validate_namespace_selector(selector: Any) -> None:
    if not isinstance(selector, dict):
        raise ValueError("namespaceSelector must be a mapping")
    labels = selector.get("matchLabels")
    if labels is not None and not isinstance(labels, dict):
        raise ValueError("namespaceSelector.matchLabels must be a mapping")
    expressions = selector.get("matchExpressions")
    if expressions is None:
        return
    if not isinstance(expressions, list):
        raise ValueError("namespaceSelector.matchExpressions must be a list")
    allowed_operators = {"In", "NotIn", "Exists", "DoesNotExist"}
    for expression in expressions:
        if not isinstance(expression, dict) or expression.get("operator") not in allowed_operators:
            raise ValueError("namespaceSelector expression is invalid")
        values = expression.get("values", [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            raise ValueError("namespaceSelector expression values must be strings")


def _webhook_entries(
    documents: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], str]]:
    entries: list[tuple[dict[str, Any], str]] = []
    for document in documents:
        metadata = document.get("metadata") or {}
        parent_name = str(metadata.get("name") or "unknown")
        hooks = document.get("webhooks")
        if hooks is None and "webhook" in str(document.get("kind", "")).lower():
            hooks = [document]
        if hooks is None:
            continue
        if not isinstance(hooks, list) or any(not isinstance(hook, dict) for hook in hooks):
            raise ValueError("webhook entries must be mappings")
        entries.extend((hook, parent_name) for hook in hooks)
    return entries


def _index_services(services: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for service in services:
        metadata = service.get("metadata") or {}
        name = metadata.get("name")
        namespace = metadata.get("namespace", "default")
        if isinstance(name, str) and isinstance(namespace, str):
            index[(namespace, name)] = service
    return index


def _analyze_one(
    hook: dict[str, Any],
    parent_name: str,
    services: dict[tuple[str, str], dict[str, Any]],
    endpoint_slices: list[dict[str, Any]],
    now: datetime,
    own_namespace: str,
) -> dict[str, Any]:
    client_config = hook.get("clientConfig") or {}
    service_ref = client_config.get("service") or {}
    hook_name = str(hook.get("name") or parent_name)
    failure_policy = hook.get("failurePolicy", "Fail")
    reasons: list[str] = []

    if _is_virtual_resource(hook):
        return _excluded_finding(hook_name, failure_policy, "virtual-review-resource")
    if _selector_excludes_targets(hook.get("namespaceSelector"), own_namespace):
        return _excluded_finding(hook_name, failure_policy, "namespace-selector-excludes-targets")
    if not isinstance(service_ref, dict):
        return _parse_error("webhook service reference is invalid", hook_name)
    if not service_ref:
        url = client_config.get("url")
        if isinstance(url, str) and url.strip():
            return _excluded_finding(hook_name, failure_policy, "external-url-outside-inventory")
        return _parse_error("webhook has neither a service nor a valid URL", hook_name)
    if client_config.get("url"):
        return _parse_error("webhook clientConfig has both service and URL", hook_name)

    service_name = service_ref.get("name")
    namespace = service_ref.get("namespace", "default")
    if not isinstance(service_name, str) or not service_name or not isinstance(namespace, str):
        return _parse_error("webhook service name or namespace is invalid", hook_name)
    service = services.get((namespace, service_name))
    reason_codes: list[str] = []
    if service is None:
        backend_ready = False
        reason_codes.append(SERVICE_NOT_FOUND)
    else:
        backend_ready = _has_ready_endpoint(
            endpoint_slices,
            namespace,
            service_name,
            bool(((service.get("spec") or {}).get("publishNotReadyAddresses"))),
        )
        if not backend_ready:
            reason_codes.append(NO_READY_ENDPOINTS)
    missing_backend = not backend_ready
    if missing_backend:
        reasons.append(f"service {namespace}/{service_name} has no ready EndpointSlice address")

    cert_ok, cert_reason = _check_ca_bundle(
        client_config.get("caBundle"), f"{service_name}.{namespace}.svc", now
    )
    if not cert_ok:
        reasons.append(cert_reason)
        reason_codes.append(INVALID_CA_BUNDLE)

    valid_failure_policy = failure_policy in {"Fail", "Ignore"}
    if not valid_failure_policy:
        reasons.append("failurePolicy is missing or invalid")
    if not cert_ok or not valid_failure_policy:
        verdict = "RED"
    elif missing_backend:
        verdict = "RED" if failure_policy == "Fail" else "YELLOW"
    else:
        verdict = "GREEN"

    blast_radius = []
    if missing_backend:
        blast_radius.append(f"policy-guard -> svc/{service_name} MISSING")
    return {
        "webhook": hook_name,
        "missing_backend": missing_backend,
        "failure_policy": failure_policy,
        "cert_ok": cert_ok,
        "blast_radius_rules": blast_radius,
        "excluded": False,
        "verdict": verdict,
        "reasons": reasons,
        "reason_codes": reason_codes,
        "parse_error": None,
    }


def _has_ready_endpoint(
    endpoint_slices: list[dict[str, Any]],
    namespace: str,
    service_name: str,
    publish_not_ready: bool,
) -> bool:
    for endpoint_slice in endpoint_slices:
        metadata = endpoint_slice.get("metadata") or {}
        labels = metadata.get("labels") or {}
        slice_namespace = metadata.get("namespace", "default")
        if slice_namespace != namespace or labels.get(SERVICE_NAME_LABEL) != service_name:
            continue
        endpoints = endpoint_slice.get("endpoints") or []
        if not isinstance(endpoints, list):
            continue
        for endpoint in endpoints:
            if not isinstance(endpoint, dict) or not _has_address(endpoint):
                continue
            conditions = endpoint.get("conditions") or {}
            if not isinstance(conditions, dict) or conditions.get("terminating") is True:
                continue
            if conditions.get("ready") is True or publish_not_ready:
                return True
    return False


def _has_address(endpoint: dict[str, Any]) -> bool:
    addresses = endpoint.get("addresses")
    return isinstance(addresses, list) and any(
        isinstance(address, str) and address.strip() for address in addresses
    )


def _is_virtual_resource(hook: dict[str, Any]) -> bool:
    rules = hook.get("rules") or []
    resources: set[str] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        values = rule.get("resources") or []
        if isinstance(values, list):
            resources.update(str(value).lower() for value in values)
    return bool(resources) and resources.issubset(VIRTUAL_RESOURCES)


def _selector_excludes_targets(selector: Any, own_namespace: str) -> bool:
    if not isinstance(selector, dict):
        return False
    return all(
        _selector_excludes_namespace(selector, namespace)
        for namespace in {"kube-system", own_namespace}
    )


def _selector_excludes_namespace(selector: dict[str, Any], namespace: str) -> bool:
    labels = selector.get("matchLabels") or {}
    if isinstance(labels, dict) and NAMESPACE_NAME_LABEL in labels:
        if labels[NAMESPACE_NAME_LABEL] != namespace:
            return True
    expressions = selector.get("matchExpressions") or []
    if not isinstance(expressions, list):
        return False
    for expression in expressions:
        if not isinstance(expression, dict) or expression.get("key") != NAMESPACE_NAME_LABEL:
            continue
        operator = expression.get("operator")
        values = expression.get("values") or []
        if operator == "In" and namespace not in values:
            return True
        if operator == "NotIn" and namespace in values:
            return True
        if operator == "DoesNotExist":
            return True
    return False


def _check_ca_bundle(value: Any, hostname: str, now: datetime) -> tuple[bool, str]:
    if not isinstance(value, str) or not value.strip():
        return False, "caBundle is empty"
    try:
        pem = value.encode("ascii") if value.lstrip().startswith("-----BEGIN") else base64.b64decode(value, validate=True)
        certificates = x509.load_pem_x509_certificates(pem)
    except (UnicodeEncodeError, binascii.Error, ValueError):
        return False, "caBundle is not PEM-decodable"
    if not certificates:
        return False, "caBundle contains no certificates"

    minimum_expiry = now + READY_CERT_WINDOW
    for certificate in certificates:
        if certificate.not_valid_before_utc > now or certificate.not_valid_after_utc <= minimum_expiry:
            continue
        try:
            sans = certificate.extensions.get_extension_for_oid(
                ExtensionOID.SUBJECT_ALTERNATIVE_NAME
            ).value.get_values_for_type(x509.DNSName)
        except x509.ExtensionNotFound:
            continue
        if any(_dns_name_covers(name, hostname) for name in sans):
            return True, ""
    return False, "caBundle certificate is expired, too near expiry, or lacks the service SAN"


def _dns_name_covers(pattern: str, hostname: str) -> bool:
    if pattern == hostname:
        return True
    if not pattern.startswith("*."):
        return False
    suffix = pattern[2:]
    return hostname.endswith(f".{suffix}") and hostname.count(".") == pattern.count(".")


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _excluded_finding(webhook: str, failure_policy: Any, reason: str) -> dict[str, Any]:
    return {
        "webhook": webhook,
        "missing_backend": False,
        "failure_policy": failure_policy,
        "cert_ok": True,
        "blast_radius_rules": [],
        "excluded": True,
        "verdict": "SKIP",
        "reasons": [reason],
        "reason_codes": [],
        "parse_error": None,
    }


def _parse_error(message: str, webhook: str = "unknown") -> dict[str, Any]:
    return {
        "webhook": webhook,
        "missing_backend": False,
        "failure_policy": "Fail",
        "cert_ok": False,
        "blast_radius_rules": [],
        "excluded": False,
        "verdict": "RED",
        "reasons": [message],
        "reason_codes": [],
        "parse_error": message,
    }
