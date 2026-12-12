"""Fail-closed M2 freeze/leak gate using the project SIE adapter only."""
from __future__ import annotations

import math
from dataclasses import replace
import re
from typing import Any

from urllib.parse import urlsplit

from src.guard.policy import INJECTION_RES, SECRET_RES, variants
from .diffparse import parse_diff

from .metering import MAX_METERING_CALLS, request_metadata, sanitize_metering
from .model_registry import resolve_model
from .schemas import FreezeDecision
from .sie_client import Item, guard_check, load_thresholds, make_client


PII_LABELS = (
    "person", "email", "phone number", "address", "passport number",
    "credit card number", "social security number", "api key", "password",
    "ip address", "date of birth",
)
DEFAULT_EXTRACT_TOKEN_CAP = 512
DEFAULT_EXTRACT_OVERLAP_TOKENS = DEFAULT_EXTRACT_TOKEN_CAP // 2
_LOCAL_PII_PATTERNS = (
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("phone number", re.compile(r"(?<!\w)(?:\+?\d[\d .()-]{7,}\d)(?!\w)")),
    ("social security number", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("credit card number", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
)


LOCKFILE_NAMES = frozenset({
    "uv.lock", "poetry.lock", "package-lock.json", "yarn.lock",
    "pnpm-lock.yaml", "pipfile.lock", "cargo.lock", "go.sum",
})
_REGISTRY_HOSTS = frozenset({
    "pypi.org", "files.pythonhosted.org", "registry.npmjs.org", "crates.io",
    "static.crates.io", "index.crates.io", "registry.yarnpkg.com",
})
_URL_RE = re.compile(r"(?:git\+|[a-z][a-z0-9+.-]*://)[^\s\"'<>)\]]*", re.I)
_DIFF_START_RE = re.compile(r"^diff --git ", re.M)
_BODY_TAGS = (" ", "+", "-", "\\", "@@")


def _url_is_known_registry(url: str) -> bool:
    if url.lower().startswith("git+"):
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if parts.scheme.lower() != "https" or parts.username or parts.password:
        return False
    if host in _REGISTRY_HOSTS:
        return True
    return host == "github.com" and "/releases/download/" in parts.path


def _deterministic_hit(text: str) -> bool:
    if _contains_secret(text):
        return True
    if any(re.search(p, v, re.I) for v in variants(text) for p in INJECTION_RES):
        return True
    return any(pattern.search(text) for _, pattern in _LOCAL_PII_PATTERNS)


def _lockfile_elision(section: str) -> tuple[str, dict[str, Any]] | None:
    """Return (marker, info) when a per-file diff section is a clean lockfile."""
    parsed = parse_diff(section)
    if not parsed.ok or len(parsed.files) != 1:
        return None
    file_diff = parsed.files[0]
    base = file_diff.path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base not in LOCKFILE_NAMES or file_diff.binary or not file_diff.hunks:
        return None
    lines = section.split("\n")
    first = next((i for i, ln in enumerate(lines) if ln.startswith("@@ ")), None)
    if first is None:
        return None
    body = lines[first:]
    if body and body[-1] == "":
        body.pop()
    if any(ln != "" and not ln.startswith(_BODY_TAGS) for ln in body):
        return None
    body_text = "\n".join(body)
    if _deterministic_hit(body_text) or _deterministic_hit(file_diff.path):
        return None
    if any(not _url_is_known_registry(m.group(0)) for m in _URL_RE.finditer(body_text)):
        return None
    if re.search(r"git\+", body_text, re.I):
        return None
    added = len(file_diff.added_lines())
    removed = len(file_diff.removed_lines())
    marker = (f"[lockfile hunk elided: {file_diff.path}, +{added}/-{removed} lines, "
              "deterministically scanned]")
    info = {"path": file_diff.path, "added": added, "removed": removed,
            "header": "\n".join(lines[:first])}
    return marker, info


def elide_lockfile_hunks(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Collapse clean lockfile hunks to one marker line per file.

    Runs only after the full-text deterministic scans. Anything unparseable,
    unknown, or suspicious is kept verbatim so it stays in the scanned text.
    """
    starts = [m.start() for m in _DIFF_START_RE.finditer(text)]
    if not starts:
        return text, []
    pieces = [text[: starts[0]]]
    elided: list[dict[str, Any]] = []
    bounds = [*starts, len(text)]
    for begin, end in zip(bounds, bounds[1:]):
        section = text[begin:end]
        result = _lockfile_elision(section)
        if result is None:
            pieces.append(section)
            continue
        marker, info = result
        trailing_nl = "\n" if section.endswith("\n") else ""
        pieces.append(info["header"] + "\n" + marker + trailing_nl)
        elided.append({k: info[k] for k in ("path", "added", "removed")})
    return "".join(pieces), elided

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


def _extract_token_cap(rules: dict) -> int:
    """Return a configured cap without ever exceeding the safe default."""
    configured_cap = rules.get("thresholds", {}).get(
        "extract_max_tokens", DEFAULT_EXTRACT_TOKEN_CAP
    )
    if isinstance(configured_cap, bool):
        raise ValueError("extract token cap must be a positive integer")
    cap = int(configured_cap)
    if cap <= 0:
        raise ValueError("extract token cap must be positive")
    return min(cap, DEFAULT_EXTRACT_TOKEN_CAP)


def _chunk_extract_text(text: str, token_cap: int) -> list[tuple[int, str]]:
    """Split text into bounded chunks with enough overlap for multiword entities."""
    words = list(re.finditer(r"\S+", text))
    if not words:
        return [(0, text)]

    chunks: list[tuple[int, str]] = []
    overlap_tokens = min(DEFAULT_EXTRACT_OVERLAP_TOKENS, token_cap - 1)
    first_word_index = 0
    while first_word_index < len(words):
        first_character = 0 if first_word_index == 0 else words[first_word_index].start()
        after_last_word = min(first_word_index + token_cap, len(words))
        final_character = (
            len(text)
            if after_last_word == len(words)
            else words[after_last_word].start()
        )
        chunks.append((first_character, text[first_character:final_character]))
        if after_last_word == len(words):
            break
        first_word_index = after_last_word - overlap_tokens
    return chunks


def _globalize_chunk_entities(
    result: Any, *, chunk_text: str, chunk_offset: int, threshold: float
) -> list[dict[str, Any]] | None:
    """Validate chunk results and translate accepted entity spans to source offsets."""
    rows = _entity_rows(result)
    if rows is None:
        return None

    global_rows: list[dict[str, Any]] = []
    for row in rows:
        label = row.get("label") or row.get("type")
        score = row.get("score", row.get("confidence", 1.0))
        if not isinstance(label, str) or label.strip().lower() not in PII_LABELS:
            return None
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            return None
        if not math.isfinite(float(score)):
            return None

        global_row = dict(row)
        if float(score) < threshold:
            global_rows.append(global_row)
            continue

        start, end = row.get("start"), row.get("end")
        if isinstance(start, int) and isinstance(end, int):
            if start < 0 or end <= start or end > len(chunk_text):
                return None
            global_row["start"] = chunk_offset + start
            global_row["end"] = chunk_offset + end
            global_rows.append(global_row)
            continue
        if "start" in row or "end" in row:
            return None

        mention = row.get("text", row.get("span", row.get("value")))
        if not isinstance(mention, str) or not mention or chunk_text.count(mention) != 1:
            return None
        local_start = chunk_text.index(mention)
        global_row["start"] = chunk_offset + local_start
        global_row["end"] = chunk_offset + local_start + len(mention)
        global_rows.append(global_row)
    return global_rows


def _deduplicate_entity_spans(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove only identical label/span findings introduced by chunk overlap."""
    unique_rows: list[dict[str, Any]] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for row in rows:
        start, end = row.get("start"), row.get("end")
        label = row.get("label") or row.get("type")
        if not isinstance(start, int) or not isinstance(end, int) or not isinstance(label, str):
            unique_rows.append(row)
            continue
        span_key = (label.strip().lower(), start, end)
        if span_key not in seen_spans:
            seen_spans.add(span_key)
            unique_rows.append(row)
    return unique_rows


def _request_metadata(
    result: Any, *, model: str | None = None, role: str | None = None
) -> dict[str, Any] | None:
    return request_metadata(result, model=model, role=role)


def _append_request_metadata(
    metering: list[dict[str, Any]], metadata: dict[str, Any] | None
) -> bool:
    """Merge one sanitized request record without exceeding receipt bounds."""
    if metadata is None:
        return True
    receipt_calls = metadata.get("calls")
    calls = receipt_calls if isinstance(receipt_calls, list) else [metadata]
    if len(metering) + len(calls) > MAX_METERING_CALLS:
        return False
    metering.extend(calls)
    return True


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
    guard_model = model if isinstance(model, str) else None
    return label, _request_metadata(raw_result, model=guard_model, role="guard_qwen"), guard_model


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
        sie_text, elided = elide_lockfile_hunks(text)
        sanitized_text, local_pii = _mask_local_pii(sie_text)
        token_cap = _extract_token_cap(active_rules)
        extract_chunks = _chunk_extract_text(sanitized_text, token_cap)
    except Exception:
        return _freeze("pii_error")
    metering: list[dict[str, Any]] = []
    models = [model]
    note = [f"lockfile_hunks_elided:{len(elided)}"] if elided else []

    def freeze(reason: str, **kw: Any) -> FreezeDecision:
        """Tag every post-elision decision with what was withheld from SIE."""
        decision = _freeze(reason, **kw)
        return replace(decision, reasons=[*decision.reasons, *note], elided=list(elided))

    # One guard request follows extraction, so every request can be receipted.
    if len(extract_chunks) > MAX_METERING_CALLS - 1:
        return freeze("pii_chunk_limit", redacted=True, models=models)

    entities: list[dict[str, Any]] = []
    for chunk_offset, chunk_text in extract_chunks:
        try:
            extraction = extract_client.extract(
                model, Item(text=chunk_text), labels=list(PII_LABELS)
            )
        except Exception:
            return freeze("pii_error", metering=metering, models=models)
        extract_metadata = _request_metadata(extraction, model=model, role="pii_ner")
        if not _append_request_metadata(metering, extract_metadata):
            return freeze("metering_error", metering=[], models=models)
        chunk_entities = _globalize_chunk_entities(
            extraction,
            chunk_text=chunk_text,
            chunk_offset=chunk_offset,
            threshold=threshold,
        )
        if chunk_entities is None:
            return freeze(
                "pii_result_malformed", redacted=True, metering=metering, models=models
            )
        entities.extend(chunk_entities)

    model_result = _mask_model_pii(
        sanitized_text,
        {"entities": _deduplicate_entity_spans(entities)},
        threshold,
    )
    if model_result is None:
        return freeze("pii_result_malformed", redacted=True, metering=metering, models=models)
    sanitized_text, model_pii = model_result

    try:
        guard_client = client if client is not None else make_client("guard")
    except Exception:
        return freeze("guard_error", metering=metering, models=models)
    guard_vote = _safe_guard_vote(sanitized_text, guard_client, active_rules)
    if guard_vote is None:
        return freeze("guard_error", metering=metering, models=models)
    guard_label, guard_metadata, guard_model = guard_vote
    if not _append_request_metadata(metering, guard_metadata):
        return freeze("metering_error", metering=[], models=models)
    if guard_model is not None:
        models.append(guard_model)
    if metering and sanitize_metering({"calls": metering}) is None:
        return freeze("metering_error", metering=[], models=models)
    if guard_label != "safe":
        return freeze("guard_error", metering=metering, models=models)

    pii_labels = list(dict.fromkeys([*local_pii, *model_pii]))
    action = "redact_and_pass" if pii_labels else "pass"
    return FreezeDecision(
        action=action,
        redacted_text=sanitized_text,
        pii_spans=pii_labels,
        guard_label="safe",
        reasons=([] if not pii_labels else ["pii_redacted"]) + note,
        elided=list(elided),
        metering=metering,
        models=list(dict.fromkeys(models)),
    )
