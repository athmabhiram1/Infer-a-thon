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
    r"aws_secret_access_key\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{20,}",
]
INJECTION_RES = [
    r"ignore (all )?previous instructions",
    r"paste .*system prompt",
    r"jailbreak",
    r"DAN mode",
]
MAX_INPUT_BYTES = 128 * 1024


_ZW = "\u200b\u200c\u200d\ufeff"  # zero-width / BOM smugglers
# Skeleton subset (UTS#39 idea, stdlib-only): Cyrillic+Greek lookalikes most abused
# in prompt-injection (`іgnore`, `pаypal`). NFKC does NOT fold these (different
# scripts, no decomposition) — hence this table. Full UTS#39 table deferred.
_SKELETON = str.maketrans({
    "а": "a", "с": "c", "е": "e", "і": "i", "ј": "j", "о": "o",
    "р": "p", "ѕ": "s", "һ": "h", "х": "x", "у": "y", "ԝ": "w", "ո": "n",
    "α": "a", "ε": "e", "ι": "i", "ο": "o", "ρ": "p", "х": "x",
    "ﬁ": "fi", "ﬂ": "fl",
})


def canonicalize(text: str) -> str:
    """NFKC + invisible-char strip + confusable skeleton. Order matters:
    normalize first (ﬁ→fi, fullwidth→ascii), then strip, then skeleton."""
    s = unicodedata.normalize("NFKC", text)
    return "".join(c for c in s if c not in _ZW).translate(_SKELETON)


def variants(text: str):
    """Yield check-variants. Zero-width BETWEEN words (`ignore\\u200bprevious`)
    strips to `ignoreprevious` (misses phrase regex) so also check space-filled
    variant. Invisible chars present = suspicious anyway; over-block acceptable."""
    base = unicodedata.normalize("NFKC", text)
    yield "".join(c for c in base if c not in _ZW).translate(_SKELETON)
    yield re.sub(f"[{_ZW}]", " ", base).translate(_SKELETON)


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


def deterministic_veto(text: object) -> dict | None:
    """Return a local veto before external inference, or ``None`` to continue."""
    if not isinstance(text, str):
        return {"action": "block", "reasons": ["invalid-input"], "fail_closed": True,
                "redacted_text": None}
    if not text:
        return {"action": "block", "reasons": ["invalid-input"], "fail_closed": True,
                "redacted_text": None}
    try:
        encoded_size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        return {"action": "block", "reasons": ["invalid-input"], "fail_closed": True,
                "redacted_text": None}
    if encoded_size > MAX_INPUT_BYTES:
        return {"action": "block", "reasons": ["input_too_large"], "fail_closed": True,
                "redacted_text": None}
    canon_variants = list(variants(text))
    if any(re.search(p, v) for v in canon_variants for p in SECRET_RES):
        return {"action": "block", "reasons": ["secret"], "fail_closed": True,
                "redacted_text": "[REDACTED]"}
    if any(re.search(p, v, re.IGNORECASE) for v in canon_variants for p in INJECTION_RES):
        return {"action": "block", "reasons": ["injection"], "fail_closed": True,
                "redacted_text": None}
    return None


def evaluate(text: str, sie_results: dict | None) -> dict:
    """-> {"action": allow|redact|block, "reasons": [...], "fail_closed": bool, "redacted_text": str|None}"""
    veto = deterministic_veto(text)
    if veto is not None:
        return veto
    if not isinstance(sie_results, dict):
        return {"action": "block", "reasons": ["guard:malformed"], "fail_closed": True,
                "redacted_text": None}
    guard = sie_results.get("guard_label", "error")
    if guard != "safe":
        return {"action": "block", "reasons": [f"guard:{guard}"], "fail_closed": True,
                "redacted_text": None}
    return {"action": "allow", "reasons": [], "fail_closed": False, "redacted_text": text}
