"""Wave-2 /gate pipeline helpers: leak scan, advisory lanes, remediation proposals.

SIE senses, Python decides. Nothing here can raise a verdict above what the
deterministic gate already produced:

* ``run_leak`` can only add a RED reason (fail closed on any error).
* ``run_advisory`` (narrate + decide) is advisory text only. It receives reason
  codes and sanitized scalar metadata, never the raw diff, and every failure or
  timeout becomes ``None``.
* ``public_proposal`` / ``ProposalStore`` shape the remediation proposal for the
  response and remember (server-side) what ``/gate/recheck`` may trust.
"""
from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from typing import Any

LEAK_CONTAMINATED = "leak:contaminated"
LEAK_ERROR = "leak:error"

# Hard wall-clock bounds. Read at call time so tests can shrink them.
ADVISORY_TIMEOUT_S = 20.0
REMEDIATE_TIMEOUT_S = 90.0

_STATUSES = {"verified", "failed", "unavailable"}
_DECISIONS = {"merge_ready", "needs_review", "block"}


class TimedCall:
    """Run ``fn`` on a daemon thread; ``wait`` never blocks past its deadline.

    A timed-out call keeps running in the background (threads cannot be killed)
    but cannot delay the response or interpreter shutdown.
    """

    def __init__(self, fn: Callable[..., Any], *args: Any) -> None:
        self._done = threading.Event()
        self._value: Any = None
        self._failed = False
        threading.Thread(target=self._run, args=(fn, args), daemon=True).start()

    def _run(self, fn: Callable[..., Any], args: tuple) -> None:
        try:
            self._value = fn(*args)
        except BaseException:  # noqa: BLE001 - any failure is "no result"
            self._failed = True
        finally:
            self._done.set()

    def wait(self, timeout: float) -> tuple[bool, Any]:
        """Return ``(True, value)`` on success, ``(False, None)`` on timeout/error."""
        if not self._done.wait(max(0.0, timeout)) or self._failed:
            return False, None
        return True, self._value


def call_with_timeout(fn: Callable[..., Any], timeout: float, *args: Any) -> tuple[bool, Any]:
    return TimedCall(fn, *args).wait(timeout)


# ---------------------------------------------------------------------------
# M2 leak scan
# ---------------------------------------------------------------------------

def default_leak(text: str) -> dict:
    """Production leak scan (bge-m3 via SIE) against the frozen eval set."""
    from src.freezer.leak import leak_scan, load_eval_set

    return leak_scan(text, load_eval_set())


def run_leak(text: str, leak_fn: Callable[[str], dict]) -> tuple[str | None, list[dict]]:
    """Return ``(reason_code | None, metering_calls)``. Any doubt => a RED code."""
    try:
        result = leak_fn(text)
    except Exception:
        return LEAK_ERROR, []
    if not isinstance(result, Mapping):
        return LEAK_ERROR, []
    raw = result.get("metering")
    metering = [dict(c) for c in raw if isinstance(c, Mapping)] if isinstance(raw, list) else []
    verdict = result.get("verdict")
    if verdict == "clean":
        return None, metering
    if verdict == "contaminated":
        if result.get("reason") == "leak_scan_error":
            return LEAK_ERROR, metering
        return LEAK_CONTAMINATED, metering
    return LEAK_ERROR, metering


# ---------------------------------------------------------------------------
# Advisory lanes (narrate + decide)
# ---------------------------------------------------------------------------

def default_narrate(verdict: str, reasons: list[str], context: dict) -> dict:
    from src.gate.narrate import narrate

    return narrate(verdict, reasons, context)


def default_decide(summary: dict) -> dict:
    from src.gate.decide import decide_merge_ready

    return decide_merge_ready(summary, timeout_s=ADVISORY_TIMEOUT_S)


def diff_context(diff: str, route: str, guard_label: str | None, fail_closed: bool) -> dict:
    """Allow-listed scalar metadata. Counts only, never diff content."""
    lines = diff.splitlines()
    files = sum(1 for ln in lines if ln.startswith("+++ "))
    changed = sum(
        1 for ln in lines
        if (ln.startswith("+") and not ln.startswith("+++"))
        or (ln.startswith("-") and not ln.startswith("---"))
    )
    ctx: dict = {"route": route, "file_count": files, "lines_changed": changed,
                 "fail_closed": bool(fail_closed)}
    if isinstance(guard_label, str):
        ctx["guard_label"] = guard_label
    return ctx


def _metering_dict(value: Any) -> list[dict]:
    return [dict(value)] if isinstance(value, Mapping) else []


def run_advisory(
    verdict: str,
    reasons: list[str],
    context: dict,
    narrate_fn: Callable[..., dict] | None,
    decide_fn: Callable[[dict], dict] | None,
    informational: list[str] | None = None,
) -> tuple[str | None, dict | None, list[dict]]:
    """Return ``(summary, advisory, metering_calls)``. Never raises, bounded wait."""
    codes = [r for r in reasons if isinstance(r, str)]
    info = [r for r in (informational or []) if isinstance(r, str)]
    # The narrator gets only the codes that decided the verdict as reasons;
    # informational codes travel separately in the context and are labelled as such.
    blocking = [r for r in codes if r not in info]
    narrate_ctx = dict(context)
    if info:
        narrate_ctx["informational_codes"] = info
    deadline = time.monotonic() + ADVISORY_TIMEOUT_S
    narrate_call = TimedCall(narrate_fn, verdict, blocking, narrate_ctx) if narrate_fn else None
    summary_for_decide = {"verdict": verdict, "reasons": codes, **context}
    decide_call = TimedCall(decide_fn, summary_for_decide) if decide_fn else None

    summary: str | None = None
    advisory: dict | None = None
    metering: list[dict] = []

    if narrate_call is not None:
        ok, res = narrate_call.wait(deadline - time.monotonic())
        if ok and isinstance(res, Mapping):
            metering += _metering_dict(res.get("metering"))
            text = res.get("text")
            if isinstance(text, str) and text.strip() and not res.get("error"):
                summary = text
    if decide_call is not None:
        ok, res = decide_call.wait(deadline - time.monotonic())
        if ok and isinstance(res, Mapping):
            metering += _metering_dict(res.get("metering"))
            decision, conf = res.get("decision"), res.get("confidence")
            if (decision in _DECISIONS and isinstance(conf, (int, float))
                    and not isinstance(conf, bool) and math.isfinite(conf) and 0 <= conf <= 1):
                advisory = {"merge_ready": decision == "merge_ready",
                            "decision": decision, "confidence": float(conf)}
                rich = res.get("advisory")
                # decide.py's threshold-gated advisory wins when well-formed;
                # the verdict is never derived from it.
                if (isinstance(rich, Mapping) and isinstance(rich.get("merge_ready"), bool)
                        and rich.get("decision") in _DECISIONS):
                    advisory = dict(rich)
    return summary, advisory, metering


# ---------------------------------------------------------------------------
# Remediation proposals
# ---------------------------------------------------------------------------

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _short(value: Any, limit: int) -> str | None:
    return value[:limit] if isinstance(value, str) else None


def _pytest_summary(raw: Any) -> dict | None:
    if not isinstance(raw, Mapping):
        return None
    tail = _short(raw.get("tail"), 400)
    return {"exit_code": _int_or_none(raw.get("exit_code")),
            "passed": _int_or_none(raw.get("passed")),
            "failed": _int_or_none(raw.get("failed")),
            "tail": tail}


class ProposalStore:
    """Bounded server-side memory of what remediation actually produced."""

    def __init__(self, max_items: int = 64) -> None:
        self._items: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_items

    def put(self, entry: dict) -> str:
        import secrets

        pid = "rp_" + secrets.token_hex(8)
        with self._lock:
            self._items[pid] = entry
            while len(self._items) > self._max:
                self._items.popitem(last=False)
        return pid

    def get(self, pid: str) -> dict | None:
        with self._lock:
            return self._items.get(pid)


PROPOSALS = ProposalStore()


def unavailable_proposal(reason: str) -> dict:
    return {"status": "unavailable", "test_file": None, "pytest": None,
            "patch_sha256": None, "reason": reason, "proposal_id": None}


def public_proposal(raw: Any, diff: str, store: ProposalStore | None = None) -> dict | None:
    """Reduce a remediation result to the safe response shape (no test_source).

    The proposal's own ``patch_sha256`` must match the diff we sent, and
    ``verified`` additionally needs a clean pytest run; otherwise the status is
    downgraded. Callback self-assertions never create trust.
    """
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        return unavailable_proposal("malformed remediation result")
    expected = sha256_text(diff)
    status = raw.get("status") if raw.get("status") in _STATUSES else "unavailable"
    pytest_info = _pytest_summary(raw.get("pytest"))
    if raw.get("patch_sha256") != expected and status != "unavailable":
        status = "unavailable"
    if status == "verified" and not (
        pytest_info and pytest_info["exit_code"] == 0 and (pytest_info["failed"] or 0) == 0
    ):
        status = "failed"
    test_file = _short(raw.get("test_file"), 200)
    out = {"status": status, "test_file": test_file, "pytest": pytest_info,
           "patch_sha256": expected if raw.get("patch_sha256") == expected else None,
           "reason": _short(raw.get("reason"), 200), "proposal_id": None}
    if status == "verified":
        out["proposal_id"] = (store or PROPOSALS).put(
            {"patch_sha256": expected, "status": "verified", "pytest": pytest_info})
    return out
