"""Advisory typed decision via SIE ``POST /v1/decisions`` (fastino/GLiNER2.5-Decide).

Contract verified against the SIE docs (see docs/sie-narrate-decide-notes.md):
request ``{model, input, questions:[{type:"choice", name, instructions,
choices:[{value}]}]}``; response ``answers[i] = {type:"choice", name, choice,
confidence, probabilities:[{value, probability}]}``. The sie-sdk has no
``/v1/decisions`` method, so this is a minimal httpx POST.

Advisory only: the result never carries a gate verdict and the function never
raises. A 503 MODEL_LOADING (cold start) is retried honoring Retry-After.
"""
from __future__ import annotations

import math
import os
import re
import time

import httpx

from src.guard.policy import SECRET_RES, variants

from .metering import request_metadata
from .model_registry import assert_allowed

CHOICES = ("merge_ready", "needs_review", "block")
SERVERLESS_URL = "https://api.superlinked.com"
LOCAL_URL = "http://localhost:8080"
MAX_STATE_CHARS = 1200  # GLiNER2.5-Decide row is 512 tokens; never truncated server-side
_SCALAR_KEYS = ("verdict", "route", "guard_label", "reasons", "secret_hits",
                "pii_hits", "injection_hits", "file_count", "lines_changed",
                "degraded", "fail_closed", "rerank_margin", "tests_passed")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")
_INSTRUCTIONS = ("Given this redacted code-gate summary, is the change ready to "
                 "merge, does it need human review, or must it be blocked?")


def _secret(text: str) -> bool:
    return any(re.search(p, v) for v in variants(text) for p in SECRET_RES)


def render_state(summary: dict) -> str:
    """Deterministic, bounded, secret-free text view of a summary dict."""
    lines = []
    for key in _SCALAR_KEYS:
        if not isinstance(summary, dict) or key not in summary:
            continue
        val = summary[key]
        if isinstance(val, (list, tuple)):
            parts = [str(v) for v in val[:12] if _TOKEN_RE.fullmatch(str(v)) and not _secret(str(v))]
            val = ",".join(parts)
        elif isinstance(val, str):
            val = "[REDACTED]" if (_secret(val) or not _TOKEN_RE.fullmatch(val)) else val
        elif not isinstance(val, (bool, int, float)):
            continue
        lines.append(f"{key}: {val}")
    return "\n".join(lines)[:MAX_STATE_CHARS]


def _base_url() -> str:
    explicit = os.environ.get("SIE_BASE_URL")
    if explicit:
        return explicit.rstrip("/")
    return SERVERLESS_URL if os.environ.get("SIE_API_KEY") else LOCAL_URL


def _make_client(timeout_s: float) -> httpx.Client:
    key = os.environ.get("SIE_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return httpx.Client(base_url=_base_url(), headers=headers, timeout=timeout_s)


def _result(decision=None, confidence=None, served=False, model=None,
            metering=None, error=None, probabilities=None) -> dict:
    return {"decision": decision, "confidence": confidence, "served": served,
            "model": model, "metering": metering, "error": error,
            "probabilities": probabilities}


def _parse(body) -> tuple[str, float, dict] | None:
    answers = body.get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, list) or len(answers) != 1 or not isinstance(answers[0], dict):
        return None
    ans = answers[0]
    choice, conf, probs = ans.get("choice"), ans.get("confidence"), ans.get("probabilities")
    if ans.get("type") != "choice" or choice not in CHOICES or not isinstance(probs, list):
        return None
    if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(conf) \
            or not 0 <= conf <= 1:
        return None
    table = {}
    for p in probs:
        if not isinstance(p, dict) or p.get("value") not in CHOICES:
            return None
        pv = p.get("probability")
        if isinstance(pv, bool) or not isinstance(pv, (int, float)) or not math.isfinite(pv) \
                or not 0 <= pv <= 1:
            return None
        table[p["value"]] = float(pv)
    if set(table) != set(CHOICES):
        return None
    return choice, float(conf), table


def decide_merge_ready(summary: dict, client=None, rules: dict | None = None,
                       timeout_s: float | None = None) -> dict:
    """Return ``{decision, confidence, served, model, metering, error, probabilities}``.

    ``client`` is an ``httpx.Client`` (tests inject a MockTransport one).
    Never raises; failure => ``decision`` None.
    """
    model = None
    owns_client = False
    try:
        if rules is None:
            from .sie_client import load_thresholds
            rules = load_thresholds()
        model = (rules.get("models") or {}).get("decide")
        if not model:
            return _result(error="no decide model configured")
        assert_allowed(model)
        if timeout_s is None:
            timeout_s = float((rules.get("demo") or {}).get("provision_timeout_s", 900))
        state = render_state(summary)
        if not state:
            return _result(model=model, error="empty summary")
        payload = {"model": model, "input": state, "questions": [{
            "type": "choice", "name": "merge_readiness",
            "instructions": _INSTRUCTIONS,
            "choices": [{"value": c} for c in CHOICES]}]}
        if client is None:
            client = _make_client(min(timeout_s, 60.0))
            owns_client = True
        deadline = time.monotonic() + timeout_s
        while True:
            resp = client.post("/v1/decisions", json=payload)
            if resp.status_code == 503 and time.monotonic() < deadline:
                try:
                    wait = float(resp.headers.get("Retry-After", 5))
                except ValueError:
                    wait = 5.0
                time.sleep(max(0.0, min(wait, 15.0, deadline - time.monotonic())))
                continue
            break
        if resp.status_code != 200:
            return _result(model=model, error=f"HTTP {resp.status_code}")
        body = resp.json()
        parsed = _parse(body)
        metering = request_metadata(body, model=model, role="decide")
        if parsed is None:
            return _result(model=model, metering=metering, error="malformed response")
        decision, conf, table = parsed
        return _result(decision, conf, True, model, metering, None, table)
    except Exception as exc:  # advisory: never block the gate
        return _result(model=model, error=f"{type(exc).__name__}: {str(exc)[:160]}")
    finally:
        if owns_client and client is not None:
            try:
                client.close()
            except Exception:
                pass
