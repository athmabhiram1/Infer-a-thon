"""Dry-run PR comment log: renders the comment BatonGate WOULD post, never posts it.

No network, no GitHub token. The only side effect is one local file under
``runs/comments/``. Every failure is swallowed so the gate verdict is unaffected.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

log = logging.getLogger("batongate.comment_log")

EVIDENCE_ID_RE = re.compile(r"^ev_[0-9a-f]{12}$")
COMMENT_DIR = Path("runs") / "comments"
_BADGE = {"GREEN": "🟢 GREEN", "YELLOW": "🟡 YELLOW", "RED": "🔴 RED"}
_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./-]{0,99}$")

# Severity gate. A finding is a verdict reason of the form ``<rule>:<file>:<line>``
# (e.g. ``auth_missing_empty_credential_guard:src/auth.py:42``). It is kept only
# with (1) file:line, (2) the verbatim added line at that location, secret-redacted,
# and (3) a policy reference (the rule id). Nothing is invented: a reason without
# a locatable added line is not a finding and is not rendered as one.
MAX_FINDINGS = 3
_FINDING_RE = re.compile(r"^([a-z][a-z0-9_]*):([^:\s]+):([1-9][0-9]{0,8})$")
_SEVERITY_RANK = {"high": 3, "medium": 2, "low": 1}
# Known rule severities. Others inherit from the verdict colour (RED high, YELLOW medium).
_RULE_SEVERITY = {"auth_missing_empty_credential_guard": "high"}
_COLOR_SEVERITY = {"RED": "high", "YELLOW": "medium", "GREEN": "low"}
_EVIDENCE_MAX = 160
REDACTED = "[REDACTED_SECRET]"


def comment_log_enabled() -> bool:
    """BATONGATE_COMMENT_LOG: default on; "0"/"off"/"false"/"no" disables."""
    return os.environ.get("BATONGATE_COMMENT_LOG", "on").strip().lower() not in (
        "0", "off", "false", "no")


def valid_evidence_id(evidence_id: object) -> bool:
    return isinstance(evidence_id, str) and EVIDENCE_ID_RE.fullmatch(evidence_id) is not None


def _line(text: object) -> str:
    return " ".join(str(text).split())


def _mentions(owner: object) -> str:
    handles = []
    for part in re.split(r"[,\s]+", owner if isinstance(owner, str) else ""):
        h = part.lstrip("@")
        if h and _HANDLE_RE.match(h):
            handles.append(f"@{h}")
    return " ".join(handles)


def _agent_note(agent: object) -> str:
    if not isinstance(agent, dict) or "skipped" in agent or "agent_proposed" not in agent:
        return "agent_loop: skipped"
    agree = agent.get("agreement")
    word = "agreement" if agree is True else "disagreement" if agree is False else "agreement unknown"
    return (f"agent_loop: agent proposed {_line(agent.get('agent_proposed'))}, "
            f"python computed {_line(agent.get('python_computed'))}, {word}")


def _redact_evidence(text: str) -> str:
    """One line, no backticks, secrets replaced wholesale, bounded length."""
    from src.guard.policy import SECRET_RES, variants
    line = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    if any(re.search(p, var) for var in (line, *variants(line)) for p in SECRET_RES):
        return REDACTED
    line = line.replace("`", "'")
    return line if len(line) <= _EVIDENCE_MAX else line[:_EVIDENCE_MAX - 3] + "..."


def _added_lines(diff: object) -> dict:
    out: dict = {}
    if not isinstance(diff, str) or not diff:
        return out
    try:
        from src.gate.diffparse import parse_diff
        for fd in parse_diff(diff).files:
            if getattr(fd, "binary", False):
                continue
            for no, text in fd.added_lines():
                if isinstance(no, int) and no > 0:
                    out.setdefault((fd.path, no), text)
    except Exception:  # noqa: BLE001
        return {}
    return out


def findings_from(verdict: dict, diff: object = None) -> tuple[list[dict], int]:
    """Return ``(kept, omitted)``. Kept: at most MAX_FINDINGS, highest severity first
    (ties keep the verdict's own reason order). ``omitted`` counts only findings that
    passed the evidence gate but fell below the cap."""
    v = verdict if isinstance(verdict, dict) else {}
    why = v.get("why") if isinstance(v.get("why"), list) else []
    default = _COLOR_SEVERITY.get(str(v.get("verdict", "")), "medium")
    added = _added_lines(diff)
    valid: list[dict] = []
    seen: set = set()
    for w in why:
        m = _FINDING_RE.match(w) if isinstance(w, str) else None
        if not m or w in seen:
            continue
        rule, path, line = m.group(1), m.group(2), int(m.group(3))
        text = added.get((path, line))
        if text is None:
            continue
        seen.add(w)
        valid.append({"rule": rule, "file": path, "line": line,
                      "severity": _RULE_SEVERITY.get(rule, default),
                      "evidence": _redact_evidence(text)})
    ranked = sorted(valid, key=lambda f: -_SEVERITY_RANK[f["severity"]])  # stable
    return ranked[:MAX_FINDINGS], max(0, len(ranked) - MAX_FINDINGS)


def render_comment(verdict: dict, diff: object = None) -> str:
    """Markdown exactly as it would be posted, built only from verdict fields
    (plus the server-held diff, used solely to quote redacted evidence lines)."""
    v = verdict if isinstance(verdict, dict) else {}
    color = str(v.get("verdict", ""))
    why = v.get("why") if isinstance(v.get("why"), list) else []
    tests = v.get("tests_to_run") if isinstance(v.get("tests_to_run"), list) else []
    out = [
        "> dry run, not posted",
        "",
        f"## BatonGate: {_BADGE.get(color, _line(color) or 'UNKNOWN')}",
        "",
        "**Why**",
    ]
    out += [f"- {_line(w)}" for w in why] or ["- (none)"]
    kept, omitted = findings_from(v, diff)
    if kept or omitted:
        out += ["", "**Findings**"]
        out += [f"- [{f['severity']}] `{_line(f['file']).replace('`', '')}:{f['line']}` "
                f"`{f['evidence']}` (policy: `{f['rule']}`)" for f in kept]
        if omitted:
            out.append(f"{omitted} findings omitted (below severity cap)")
    out += ["", "**Tests to run**"]
    out += [f"- `{_line(t).replace('`', '')}`" for t in tests] or ["- (none)"]
    owner = _mentions(v.get("owner_to_tag"))
    out += ["", f"**Owner:** {owner or '(none)'}", "",
            f"evidence_id: `{_line(v.get('evidence_id', ''))}`", "",
            _agent_note(v.get("agent_loop")), ""]
    return "\n".join(out)


def write_comment_log(evidence_id: str, markdown: str, base: Path | None = None) -> Path | None:
    """Save to runs/comments/<evidence_id>.md. Returns the path, or None on any failure."""
    try:
        if not valid_evidence_id(evidence_id):
            return None
        d = Path(base) if base is not None else COMMENT_DIR
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{evidence_id}.md"
        path.write_text(markdown, encoding="utf-8")
        return path
    except Exception:  # noqa: BLE001 - logging must never affect the gate
        log.warning("comment log write failed", exc_info=True)
        return None


def read_comment_log(evidence_id: str, base: Path | None = None) -> str | None:
    if not valid_evidence_id(evidence_id):
        return None
    try:
        path = (Path(base) if base is not None else COMMENT_DIR) / f"{evidence_id}.md"
        return path.read_text(encoding="utf-8") if path.is_file() else None
    except Exception:  # noqa: BLE001
        return None


def would_post(verdict: dict, diff: object = None) -> str | None:
    """Render + save when enabled. Never raises; returns None when off or on failure."""
    try:
        if not comment_log_enabled():
            return None
        md = render_comment(verdict, diff)
        write_comment_log(str(verdict.get("evidence_id", "")), md)
        return md
    except Exception:  # noqa: BLE001
        log.warning("comment render failed", exc_info=True)
        return None
