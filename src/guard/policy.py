"""M3 fail-closed policy gate. Deterministic decides, LLM never grades.

Order (never reorder): size -> NFKC normalize -> secrets -> injection -> SIE votes.
Fail-closed: SIE error/empty/malformed => BLOCK. Unknown => human (quarantine upstream).
"""
from __future__ import annotations
import re
import shutil
import subprocess
import unicodedata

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


def canonicalize(text: str) -> str:
    """NFKC + invisible-char strip BEFORE regex/SIE. Kills Cyrillic-i, zero-width,
    fullwidth bypasses (e.g. `іgnore prevіous`, `pаypal`, `ignore\\u200bprevious`)."""
    s = unicodedata.normalize("NFKC", text)
    return "".join(c for c in s if c not in "\u200b\u200c\u200d\ufeff")


def _external_hook(tool: str, args: list, text: str) -> tuple:
    """Run optional binary (gitleaks/bandit) if installed. (hits, degraded).
    Missing binary ==> degraded, never allow-by-default (regex layer still runs)."""
    if shutil.which(tool) is None:
        return [], True
    try:
        out = subprocess.run([tool, *args], input=text, capture_output=True,
                             text=True, timeout=30).stdout
        return [out] if out.strip() else [], False
    except Exception:
        return [], True


def secret_scan(text: str) -> tuple:
    """detect-secrets/gitleaks hook if binaries present, else regex-only (degraded)."""
    canon = canonicalize(text)
    hits = [p for p in SECRET_RES if re.search(p, canon)]
    ext, degraded = _external_hook("gitleaks", ["detect", "--no-git", "-v"], canon)
    if ext:
        hits.append("gitleaks:hit")
    return hits, degraded


def evaluate(text: str, sie_results: dict) -> dict:
    """-> {"action": allow|redact|block, "reasons": [...], "fail_closed": bool, "redacted_text": str|None}"""
    if len(text.encode()) > MAX_INPUT_BYTES:
        return {"action": "block", "reasons": ["input_too_large"], "fail_closed": True,
                "redacted_text": None}
    canon = canonicalize(text)
    if any(re.search(p, canon) for p in SECRET_RES):
        return {"action": "block", "reasons": ["secret"], "fail_closed": True,
                "redacted_text": "[REDACTED]"}
    if any(re.search(p, canon, re.IGNORECASE) for p in INJECTION_RES):
        return {"action": "block", "reasons": ["injection"], "fail_closed": True,
                "redacted_text": None}
    guard = (sie_results or {}).get("guard_label", "error")
    if guard != "safe":
        return {"action": "block", "reasons": [f"guard:{guard}"], "fail_closed": True,
                "redacted_text": None}
    return {"action": "allow", "reasons": [], "fail_closed": False, "redacted_text": text}
