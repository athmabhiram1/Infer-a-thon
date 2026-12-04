"""Fail-closed M2 freeze/leak gate using the project SIE adapter only."""
from __future__ import annotations

import math
import re
from typing import Any

from src.guard.policy import SECRET_RES, variants

from .model_registry import resolve_model
from .schemas import FreezeDecision
from .sie_client import Item, guard_check, load_thresholds, make_client


PII_LABELS = (
    "person", "email", "phone number", "address", "passport number",
    "credit card number", "social security number", "api key", "password",
    "ip address", "date of birth",
)
_LOCAL_PII_PATTERNS = (
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("phone number", re.compile(r"(?<!\w)(?:\+?\d[\d .()-]{7,}\d)(?!\w)")),
    ("social security number", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("credit card number", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
)


def _freeze(
    reason: str,
    *,
    redacted: bool = False,
    metering: list[dict[str, Any]] | None = None,
    models: list[str] | None = None,
) -> FreezeDecision:
    return FreezeDecision(
        action="freeze",
        redacted_text="[REDACTED]" if redacted else "",
        pii_spans=[],
        guard_label="error",
        reasons=[reason],
        metering=metering or [],
        models=models or [],
    )


def _contains_secret(text: str) -> bool:
    return any(re.search(pattern, candidate) for candidate in variants(text) for pattern in SECRET_RES)


def _mask_local_pii(text: str) -> tuple[str, list[str]]:
    labels: list[str] = []
    masked = text
    for label, pattern in _LOCAL_PII_PATTERNS:
        if pattern.search(masked):
            labels.append(label)
            masked = pattern.sub("[REDACTED]", masked)
    return masked, labels


def _entity_rows(result: Any) -> list[dict[str, Any]] | None:
    """Accept only known extract payload shapes; unknown output is unsafe."""
    if isinstance(result, list) and all(isinstance(row, dict) for row in result):
        return result
    if not isinstance(result, dict):
        return None
    for key in ("entities", "data", "results"):
        rows = result.get(key)
        if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
            return rows
    return None


def _mask_model_pii(
    text: str, result: Any, threshold: float
) -> tuple[str, list[str]] | None:
    rows = _entity_rows(result)
    if rows is None:
        return None
    labels: list[str] = []
    spans: list[tuple[int, int]] = []
    masked_text = text
    for row in rows:
        label = row.get("label") or row.get("type")
        if not isinstance(label, str) or label.strip().lower() not in PII_LABELS:
            return None
        score = row.get("score", row.get("confidence", 1.0))
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            return None
        if not math.isfinite(float(score)):
            return None
        if float(score) < threshold:
            continue

        labels.append(label.strip().lower())
        start, end = row.get("start"), row.get("end")
        if isinstance(start, int) and isinstance(end, int):
            if start < 0 or end <= start or end > len(text):
                return None
            spans.append((start, end))
            continue
        mention = row.get("text", row.get("span", row.get("value")))
        if not isinstance(mention, str) or not mention or mention not in masked_text:
            return None
        masked_text = masked_text.replace(mention, "[REDACTED]")

    if spans:
        ordered = sorted(spans)
        if any(current[0] < previous[1] for previous, current in zip(ordered, ordered[1:])):
            return None
        for start, end in reversed(ordered):
            masked_text = masked_text[:start] + "[REDACTED]" + masked_text[end:]
    return masked_text, list(dict.fromkeys(labels))


def _request_metadata(result: Any) -> dict[str, Any] | None:
    if not isinstance(result, dict):
        return None
    request = result.get("request")
    if not isinstance(request, dict):
        return None
    allowed = (
        "served_by", "upstream", "fallback_reason", "usage", "credits_debited", "cost_usd"
    )
    metadata = {key: request[key] for key in allowed if key in request}
    return metadata or None


def _safe_guard_vote(
    text: str, client: Any, rules: dict
) -> tuple[str, dict[str, Any] | None, str | None] | None:
    try:
        result = guard_check(text, client=client, rules=rules)
    except Exception:
        return None
    label = result.get("label") if isinstance(result, dict) else None
    if not isinstance(label, str):
        return None
    raw_result = result.get("raw") if isinstance(result, dict) else None
    model = result.get("model") if isinstance(result, dict) else None
    return label, _request_metadata(raw_result), model if isinstance(model, str) else None


def freeze_or_pass(text: str, *, client: Any = None, rules: dict | None = None) -> FreezeDecision:
    """Freeze unsafe or unverifiable input; return only sanitized text.

    ``client`` is an optional offline test seam. Production uses role-scoped
    SIE clients and never falls back to non-SIE inference.
    """
    if not isinstance(text, str) or not text:
        return _freeze("invalid_input")
    if _contains_secret(text):
        return _freeze("secret", redacted=True)

    try:
        active_rules = rules if rules is not None else load_thresholds()
        model = resolve_model(active_rules, "pii_ner")
        threshold = float(active_rules["thresholds"]["gliner_threshold"])
        extract_client = client if client is not None else make_client("extract")
        sanitized_text, local_pii = _mask_local_pii(text)
        extraction = extract_client.extract(
            model, Item(text=sanitized_text), labels=list(PII_LABELS)
        )
    except Exception:
        return _freeze("pii_error")
    metering: list[dict[str, Any]] = []
    extract_metadata = _request_metadata(extraction)
    if extract_metadata is not None:
        metering.append(extract_metadata)
    models = [model]

    model_result = _mask_model_pii(sanitized_text, extraction, threshold)
    if model_result is None:
        return _freeze("pii_result_malformed", redacted=True, metering=metering, models=models)
    sanitized_text, model_pii = model_result

    try:
        guard_client = client if client is not None else make_client("guard")
    except Exception:
        return _freeze("guard_error", metering=metering, models=models)
    guard_vote = _safe_guard_vote(sanitized_text, guard_client, active_rules)
    if guard_vote is None:
        return _freeze("guard_error", metering=metering, models=models)
    guard_label, guard_metadata, guard_model = guard_vote
    if guard_metadata is not None:
        metering.append(guard_metadata)
    if guard_model is not None:
        models.append(guard_model)
    if guard_label != "safe":
        return _freeze("guard_error", metering=metering, models=models)

    pii_labels = list(dict.fromkeys([*local_pii, *model_pii]))
    action = "redact_and_pass" if pii_labels else "pass"
    return FreezeDecision(
        action=action,
        redacted_text=sanitized_text,
        pii_spans=pii_labels,
        guard_label="safe",
        reasons=[] if not pii_labels else ["pii_redacted"],
        metering=metering,
        models=list(dict.fromkeys(models)),
    )
