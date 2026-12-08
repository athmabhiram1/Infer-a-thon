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


def render_comment(verdict: dict) -> str:
    """Markdown exactly as it would be posted, built only from verdict fields."""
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


def would_post(verdict: dict) -> str | None:
    """Render + save when enabled. Never raises; returns None when off or on failure."""
    try:
        if not comment_log_enabled():
            return None
        md = render_comment(verdict)
        write_comment_log(str(verdict.get("evidence_id", "")), md)
        return md
    except Exception:  # noqa: BLE001
        log.warning("comment render failed", exc_info=True)
        return None
