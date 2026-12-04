"""M2 freeze/leak — manifest digest + memorization scan. SIE-first."""
from __future__ import annotations
from .schemas import FreezeDecision


def freeze_or_pass(text: str) -> FreezeDecision:
    # TODO(D5): gliner2-large-v1 extract (SIE) → PII-label masking → qwen3guard chat_completions.
    # Fail-closed: SIE error/empty/malformed => freeze. Secrets => freeze (never redact-and-allow to LLM).
    _ = text
    return FreezeDecision(action="freeze", redacted_text="[REDACTED]",
                           pii_spans=[], guard_label="error", reasons=["stub"])
