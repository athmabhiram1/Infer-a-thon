"""Bounded, JSON-safe provider metering helpers shared by the gate seams."""
from __future__ import annotations

from collections.abc import Mapping
import json
import math

from .model_registry import ALLOWED_MODELS


METERING_FIELDS = (
    "model",
    "role",
    "served_by",
    "upstream",
    "fallback_reason",
    "usage",
    "credits_debited",
    "cost_usd",
)
METERING_ROLES = frozenset({
    "embed",
    "rerank",
    "pii_ner",
    "guard_qwen",
    "decide",
    "narrate",
    "remediate",
})
MAX_METADATA_VALUE_BYTES = 16 * 1024
MAX_METERING_RECEIPT_BYTES = 24 * 1024
MAX_METERING_CALLS = 20
MAX_METADATA_DEPTH = 8
MAX_METADATA_ITEMS = 128
MAX_METADATA_INTEGER_BITS = 1024
USAGE_COUNTER_FIELDS = frozenset({
    "input_tokens",
    "output_tokens",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "credits_charged",
    "pairs",
    "content_input_tokens",
})


def is_valid_cost(value: object) -> bool:
    """Return whether a provider USD value is finite, nonnegative, and numeric."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        numeric_value = float(value)
    except (OverflowError, TypeError, ValueError):
        return False
    return math.isfinite(numeric_value) and numeric_value >= 0


def json_safe_copy(value: object) -> object | None:
    """Copy one bounded JSON value, returning ``None`` for unsupported input."""
    try:
        copied = _copy_json_value(value, depth=0, item_count=[0], byte_count=[0])
    except Exception:
        return None
    if copied is None and value is not None:
        return None
    encoded = _encode_json(copied)
    if encoded is None or len(encoded) > MAX_METADATA_VALUE_BYTES:
        return None
    return copied


def sanitize_metering_call(call: object) -> dict | None:
    """Retain only bounded, JSON-safe provider fields from one request record."""
    if not isinstance(call, Mapping) and call is None:
        return None
    sanitized: dict = {}
    for key in METERING_FIELDS:
        value = _read_field(call, key)
        if value is _MISSING:
            continue
        if not _is_valid_field_value(key, value):
            continue
        if key == "usage":
            copied_usage = _sanitize_usage(value)
            if copied_usage:
                sanitized[key] = copied_usage
            continue
        copied = json_safe_copy(value)
        if copied is None and value is not None:
            continue
        sanitized[key] = copied
    return sanitized or None


def sanitize_metering(receipt: object) -> dict | None:
    """Validate a single provider call or a bounded list of provider calls."""
    if not isinstance(receipt, Mapping):
        return None
    calls = receipt.get("calls")
    if isinstance(calls, list):
        if not calls or len(calls) > MAX_METERING_CALLS:
            return None
        sanitized_calls = [sanitize_metering_call(call) for call in calls]
        if any(call is None for call in sanitized_calls):
            return None
        sanitized: dict = {"calls": sanitized_calls}
    else:
        sanitized = sanitize_metering_call(receipt)
        if sanitized is None:
            return None
    encoded = _encode_json(sanitized)
    if encoded is None or len(encoded) > MAX_METERING_RECEIPT_BYTES:
        return None
    return sanitized


def request_metadata(
    response: object,
    *,
    model: str | None = None,
    role: str | None = None,
    attributed: bool = False,
) -> dict | None:
    """Read and sanitize ``response.request`` from mapping or typed SDK output.

    ``model`` and ``role`` are what the calling code asked for. They replace any
    ``model``/``role`` the provider echoed, and are dropped when not allow-listed.
    ``attributed=True`` marks a receipt this gate already attributed, so its
    validated ``model``/``role`` are kept.
    """
    request = _read_field(response, "request")
    if request is _MISSING:
        return None
    if isinstance(request, Mapping) and isinstance(request.get("calls"), list):
        receipt = sanitize_metering(request)
    else:
        call = sanitize_metering_call(request)
        receipt = sanitize_metering(call) if call is not None else None
    if receipt is None or attributed:
        return receipt
    calls = receipt["calls"] if isinstance(receipt.get("calls"), list) else [receipt]
    for call in calls:
        call.pop("model", None)
        call.pop("role", None)
        if _is_valid_field_value("model", model):
            call["model"] = model
        if _is_valid_field_value("role", role):
            call["role"] = role
    return receipt


_MISSING = object()


def _read_field(value: object, key: str) -> object:
    try:
        if isinstance(value, Mapping):
            return value.get(key, _MISSING)
        return getattr(value, key, _MISSING)
    except Exception:
        return _MISSING


def _copy_json_value(
    value: object,
    *,
    depth: int,
    item_count: list[int],
    byte_count: list[int],
) -> object | None:
    if depth > MAX_METADATA_DEPTH:
        return None
    if value is None:
        return value if _add_bytes(byte_count, 4) else None
    if isinstance(value, bool):
        return value if _add_bytes(byte_count, 5) else None
    if isinstance(value, str):
        if len(value) > MAX_METADATA_VALUE_BYTES:
            return None
        value_bytes = len(value.encode("utf-8"))
        return value if _add_bytes(byte_count, value_bytes) else None
    if isinstance(value, int):
        if value.bit_length() > MAX_METADATA_INTEGER_BITS:
            return None
        return value if _add_bytes(byte_count, len(str(value))) else None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return value if _add_bytes(byte_count, len(repr(value))) else None
    if isinstance(value, (list, tuple)):
        if not _add_items(item_count, len(value)) or not _add_bytes(byte_count, 2):
            return None
        copied_items = []
        for item in value:
            copied = _copy_json_value(
                item,
                depth=depth + 1,
                item_count=item_count,
                byte_count=byte_count,
            )
            if copied is None and item is not None:
                return None
            copied_items.append(copied)
        return copied_items
    if isinstance(value, Mapping):
        if not _add_items(item_count, len(value)) or not _add_bytes(byte_count, 2):
            return None
        copied_mapping: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > MAX_METADATA_VALUE_BYTES:
                return None
            if not _add_bytes(byte_count, len(key.encode("utf-8"))):
                return None
            copied = _copy_json_value(
                item,
                depth=depth + 1,
                item_count=item_count,
                byte_count=byte_count,
            )
            if copied is None and item is not None:
                return None
            copied_mapping[key] = copied
        return copied_mapping
    return None


def _add_items(item_count: list[int], added: int) -> bool:
    item_count[0] += added
    return item_count[0] <= MAX_METADATA_ITEMS


def _add_bytes(byte_count: list[int], added: int) -> bool:
    byte_count[0] += added
    return byte_count[0] <= MAX_METADATA_VALUE_BYTES


def _is_valid_field_value(key: str, value: object) -> bool:
    if key == "model":
        return isinstance(value, str) and value in ALLOWED_MODELS.values()
    if key == "role":
        return isinstance(value, str) and value in METERING_ROLES
    if key in {"served_by", "upstream", "fallback_reason"}:
        return isinstance(value, str) and bool(value)
    if key in {"credits_debited", "cost_usd"}:
        return is_valid_cost(value)
    if key == "usage":
        return isinstance(value, Mapping)
    return False


def _sanitize_usage(usage: Mapping[object, object]) -> dict[str, int | float]:
    """Retain only numeric usage counters required for metering evidence."""
    return {
        key: value
        for key, value in usage.items()
        if key in USAGE_COUNTER_FIELDS and is_valid_cost(value)
    }


def _encode_json(value: object) -> bytes | None:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (OverflowError, RecursionError, TypeError, ValueError):
        return None
