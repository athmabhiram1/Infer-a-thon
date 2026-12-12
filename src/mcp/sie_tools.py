"""SIE-backed MCP tools: ``guard_diff`` and ``leak_score``.

Both reuse the gate's own code paths (``freeze_or_pass``, ``leak_scan``) so the
MCP server and ``/gate`` agree. They call the SIE network service, so they need
``SIE_API_KEY`` (or ``SIE_BASE_URL`` for a self-hosted server). Credentials come
from the environment, falling back to a ``.env`` file for those two names only
(see ``env_files``). Nothing here takes a file path from the caller: rules and the leak corpus
are fixed repo files. Results never contain the diff, the corpus text or the
matched PII values.

Heavy imports (``sie_sdk``) happen inside the tool calls, so building the server
and listing tools is instant and works offline.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / "rules.yaml"
EVAL_SET_PATH = ROOT / "evals" / "leak" / "eval_set.jsonl"
ENV_NAMES = ("SIE_API_KEY", "SIE_BASE_URL")
NO_CREDENTIALS = (
    "SIE credentials not found. Set SIE_API_KEY (or SIE_BASE_URL for a self-hosted "
    "SIE server) in the MCP server's environment, or in the repo's .env file. "
    "The four local tools work without it."
)


class ToolFailure(ValueError):
    """An anticipated failure whose message is safe and useful to show the caller."""


def env_files(root: Path = ROOT) -> tuple[Path, ...]:
    """The ``.env`` files to read, in order: the checkout that holds the running code.

    ``root`` is the directory containing this ``src`` package. If that checkout is
    a git worktree (``.git`` is a file pointing into the main repo), the main
    working tree's ``.env`` is added second, so a worktree shares the main
    clone's key without a copy. Nothing outside those two files is read.
    """
    files = [root / ".env"]
    try:
        pointer = (root / ".git").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):  # a directory (normal clone) or absent
        return tuple(files)
    if not pointer.startswith("gitdir:"):
        return tuple(files)
    gitdir = Path(pointer[len("gitdir:"):].strip())
    if not gitdir.is_absolute():
        gitdir = root / gitdir
    try:
        common = (gitdir / "commondir").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return tuple(files)
    common_dir = Path(common) if Path(common).is_absolute() else gitdir / common
    main = common_dir.resolve().parent
    if main != root.resolve():
        files.append(main / ".env")
    return tuple(files)


ENV_FILES = env_files()


def _load_env_file() -> None:
    """Copy SIE_API_KEY / SIE_BASE_URL from ``ENV_FILES`` into the environment.

    Other names in the files are ignored. Values already set (by the environment
    or an earlier file) win. Nothing is logged or returned.
    """
    for env_file in ENV_FILES:
        try:
            lines = env_file.read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeError):
            continue
        _apply_env_lines(lines)


def _apply_env_lines(lines: list[str]) -> None:
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name not in ENV_NAMES or os.environ.get(name):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        if value:
            os.environ[name] = value


def require_credentials() -> None:
    """Raise a clean error when no SIE endpoint or key is configured."""
    _load_env_file()
    if not (os.environ.get("SIE_API_KEY") or os.environ.get("SIE_BASE_URL")):
        raise ToolFailure(NO_CREDENTIALS)


def _rules() -> dict:
    import yaml  # PyYAML is in requirements.txt
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def _receipts(metering: list[dict]) -> list[dict]:
    """Flatten gate metering records into one list of per-request receipts."""
    calls: list[dict] = []
    for record in metering:
        nested = record.get("calls") if isinstance(record, dict) else None
        calls.extend(nested if isinstance(nested, list) else [record])
    return [c for c in calls if isinstance(c, dict)]


def sie_metering(metering: list[dict], *, note: str | None = None) -> dict:
    """Metering block for a tool that called SIE.

    ``calls`` holds the sanitized per-request records the provider returned
    (served_by, upstream, fallback_reason, usage, credits_debited, cost_usd, plus the
    call site's ``model`` and ``role``).
    ``credits_debited`` is their sum only when every call reports it, otherwise
    ``None`` (unknown). ``cost_estimate`` is the gate's labelled list-price estimate
    (``src.gate.pricing.estimate_cost``), never a billed amount.
    """
    from src.gate.metering import sanitize_metering
    from src.gate.pricing import estimate_cost

    calls = _receipts(metering)
    clean = sanitize_metering({"calls": calls}) if calls else None
    calls = clean["calls"] if clean else []
    credits = [c.get("credits_debited") for c in calls]
    total = sum(credits) if calls and all(v is not None for v in credits) else None
    if note is None:
        note = ("credits as reported by SIE per request" if total is not None else
                "credits unknown: the SIE response did not report credits_debited")
    return {"receipts": len(calls), "credits_debited": total, "calls": calls,
            "cost_estimate": estimate_cost({"calls": calls}), "note": note}


def _no_sie_call(note: str) -> dict:
    """Metering block for a result decided locally, before any SIE request."""
    return {"receipts": 0, "credits_debited": 0, "calls": [], "note": note}


def _require_diff(diff: str) -> None:
    if not isinstance(diff, str) or not diff.strip():
        raise ToolFailure("diff must be a non-empty string")


def guard_diff(diff: str, client: Any = None) -> dict:
    """Run the gate's PII extract and guard vote on a diff (``freeze_or_pass``).

    ``client`` is a test seam; production builds role-scoped SIE clients itself.
    """
    _require_diff(diff)
    if client is None:
        require_credentials()
    from src.gate.freeze_leak import freeze_or_pass

    decision = freeze_or_pass(diff, client=client, rules=_rules())
    if "secret" in decision.reasons:
        metering = _no_sie_call("secret found by the local scan; the diff was not sent to SIE")
    else:
        metering = sie_metering(decision.metering)
    out = {
        "guard_label": decision.guard_label,
        "pii_labels": list(decision.pii_spans),
        "action": decision.action,
        "reasons": list(decision.reasons),
        "models": list(decision.models),
        "metering": metering,
    }
    if "guard_error" in decision.reasons:
        out["guard_note"] = (
            "freeze_or_pass reports guard_label 'error' and reason 'guard_error' both when "
            "the guard call failed and when the guard voted unsafe or controversial; the "
            "gate does not expose which, so this tool cannot tell them apart.")
    return out


def leak_score(diff: str, client: Any = None) -> dict:
    """Score a diff's similarity to the repo's frozen eval corpus (``leak_scan``, bge-m3).

    ``client`` is a test seam; production builds the SIE embed client itself.
    """
    _require_diff(diff)
    if client is None:
        require_credentials()
    from src.freezer.leak import leak_scan, load_eval_set

    result = leak_scan(diff, load_eval_set(str(EVAL_SET_PATH)), client=client, rules=_rules())
    if result.get("reason") == "leak_scan_error":
        detail = str(result["evidence"][-1].get("detail", ""))
        error_type = detail.split(":", 1)[0] or "unknown error"
        raise ToolFailure(
            f"leak scan failed ({error_type}). Check SIE_API_KEY / SIE_BASE_URL and "
            "that the SIE service is reachable.")
    evidence = result.get("evidence") or []
    verbatim = [e for e in evidence if str(e.get("type", "")).startswith("verbatim")]
    nearest = (verbatim or evidence or [{}])[0].get("eval_id")
    if result.get("reason") in ("verbatim_match", "empty_patch"):
        metering = _no_sie_call(f"decided locally ({result['reason']}); no SIE request was made")
    else:
        metering = sie_metering(result["metering"])
    out = {
        "leak_score": result.get("leak_score"),
        "verdict": result.get("verdict"),
        "threshold": result.get("threshold"),
        "nearest_corpus_id": nearest,
        "verbatim_hits": len(verbatim),
        "metering": metering,
    }
    if result.get("reason"):
        out["reason"] = result["reason"]
    return out
