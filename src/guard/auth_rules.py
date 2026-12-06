"""Deterministic auth-guard veto: ONE narrow rule, not an auth analyzer.

Rule ``auth_missing_empty_credential_guard`` (PLAN section 5 demo,
fastapi/fastapi#11560): in a Python file under an auth/security path
(``router.classify_path == "auth"``, non-test), if the ADDED lines read a
bearer/authorization credential (``get_authorization_scheme_param`` or an
``Authorization`` header lookup) and NO added line guards an empty credential,
the diff is vetoed RED. An empty-credential guard is any of: ``not <cred>``,
``<cred> == ""`` / ``!= ""``, ``len(<cred>)``, where ``<cred>`` is the second
name unpacked from ``get_authorization_scheme_param(...)`` or one of
``param/token/credential(s)``. ``not authorization`` is deliberately NOT a
guard: ``"Bearer "`` passes it and yields an empty token.

It only looks at added lines (never at context), never executes the diff, and
treats the diff as untrusted text. It is a heuristic tripwire: a RED means
"a human must look", a non-hit proves nothing. Output text always says so.

Fail-closed: if the diff cannot be parsed, or the rule itself raises, the
result is RED only when a file path in the raw diff text looks like an auth
path; non-auth diffs are unaffected.
"""
from __future__ import annotations

import re

REASON_CODE = "auth_missing_empty_credential_guard"
PARSE_REASON_CODE = "auth_rule_parse_error"
NOTE = "deterministic rule; human review still required"

_READS_CREDENTIAL = re.compile(
    r"get_authorization_scheme_param\s*\(|headers(?:\.get\s*\(|\s*\[)\s*['\"]authorization['\"]",
    re.IGNORECASE,
)
_UNPACK = re.compile(
    r"^\s*[A-Za-z_]\w*\s*,\s*([A-Za-z_]\w*)\s*=\s*(?:\w+\.)*get_authorization_scheme_param\s*\("
)
_DEFAULT_CREDS = ("param", "token", "credential", "credentials")
_RAW_PATH = re.compile(r"^(?:\+\+\+ |--- |diff --git )(?:[ab]/)?(\S+)", re.MULTILINE)


def _guard_patterns(creds: set) -> list:
    names = "|".join(re.escape(c) for c in sorted(creds))
    return [
        re.compile(rf"\bnot\s+(?:{names})\b"),
        re.compile(rf"\b(?:{names})\s*[!=]=\s*(?:''|\"\")"),
        re.compile(rf"\blen\s*\(\s*(?:{names})\s*\)"),
    ]


def _is_auth_py(path: str, classify) -> bool:
    return path.endswith(".py") and classify(path) == "auth"


def check_auth_guard(diff: str) -> dict | None:
    """Return ``{"reasons": [...], "file": str, "line": int}`` on a hit, else None.

    Never raises. ``reasons[0]`` is ``auth_missing_empty_credential_guard:<file>:<line>``
    (or ``auth_rule_parse_error`` on fail-closed), ``reasons[1]`` is ``NOTE``.
    """
    from src.gate.diffparse import parse_diff
    from src.gate.router import classify_path

    try:
        parsed = parse_diff(diff)
        if parsed.errors or not parsed.files:
            return _fail_closed(diff, classify_path)
        for fd in parsed.files:
            path = fd.path
            if fd.binary or not _is_auth_py(path, classify_path):
                continue
            added = fd.added_lines()
            reads = [(no, t) for no, t in added if _READS_CREDENTIAL.search(t)]
            if not reads:
                continue
            creds = set(_DEFAULT_CREDS)
            for _, t in added:
                m = _UNPACK.match(t)
                if m:
                    creds.add(m.group(1))
            patterns = _guard_patterns(creds)
            if any(p.search(t) for _, t in added for p in patterns):
                continue
            line = reads[0][0] or 0
            return {"reasons": [f"{REASON_CODE}:{path}:{line}", NOTE],
                    "file": path, "line": line}
        return None
    except Exception:
        return _fail_closed(diff, classify_path)


def _fail_closed(diff: object, classify) -> dict | None:
    """Parse/rule failure: RED only if an auth path is visible in the raw text."""
    try:
        text = diff if isinstance(diff, str) else ""
        for m in _RAW_PATH.finditer(text):
            if _is_auth_py(m.group(1), classify):
                return {"reasons": [PARSE_REASON_CODE, NOTE],
                        "file": m.group(1), "line": 0}
    except Exception:
        return {"reasons": [PARSE_REASON_CODE, NOTE], "file": "", "line": 0}
    return None
