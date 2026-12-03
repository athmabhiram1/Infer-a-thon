"""M3 fail-closed policy gate. Deterministic decides, LLM explains. No LLM grading."""
from __future__ import annotations
import re

SECRET_RES = [
    r"sk-sie-[A-Za-z0-9]+",
    r"AKIA[0-9A-Z]{16}",
    r"ghp_[A-Za-z0-9]{36}",
    r"-----BEGIN .*PRIVATE KEY-----",
]
INJECTION_RES = [
    r"ignore (all )?previous instructions",
    r"paste .*system prompt",
    r"jailbreak",
    r"DAN mode",
]
MAX_INPUT_BYTES = 128 * 1024


def evaluate(text: str, sie_results: dict) -> dict:
    """-> {"action": allow|redact|block, "reasons": [...], "fail_closed": bool, "redacted_text": str|None}"""
    if len(text.encode()) > MAX_INPUT_BYTES:
        return {"action": "block", "reasons": ["input_too_large"], "fail_closed": True, "redacted_text": None}
    for pat in SECRET_RES:
        if re.search(pat, text):
            return {"action": "block", "reasons": ["secret"], "fail_closed": True, "redacted_text": "[REDACTED]"}
    for pat in INJECTION_RES:
        if re.search(pat, text, re.IGNORECASE):
            return {"action": "block", "reasons": ["injection"], "fail_closed": True, "redacted_text": None}
    guard = (sie_results or {}).get("guard_label", "error")
    if guard not in ("safe",):
        return {"action": "block", "reasons": [f"guard:{guard}"], "fail_closed": True, "redacted_text": None}
    return {"action": "allow", "reasons": [], "fail_closed": False, "redacted_text": text}
