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
RISK_LEVELS = ("low", "medium", "high")
_Q_BLOCKS, _Q_CHOICE, _Q_RISK = "blocks_merge", "merge_readiness", "risk"
_BLOCKS_INSTR = "Given this redacted code-gate summary, does the change block merging?"
_RISK_INSTR = "Given this redacted code-gate summary, how risky is merging this change?"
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


def _questions() -> list[dict]:
    return [
        {"type": "predicate", "name": _Q_BLOCKS, "instructions": _BLOCKS_INSTR},
        {"type": "choice", "name": _Q_CHOICE, "instructions": _INSTRUCTIONS,
         "choices": [{"value": c} for c in CHOICES]},
        {"type": "score", "name": _Q_RISK, "instructions": _RISK_INSTR,
         "levels": [{"label": lv} for lv in RISK_LEVELS]},
    ]
def _result(decision=None, confidence=None, served=False, model=None,
            metering=None, error=None, probabilities=None, answers=None,
            merge_ready=False, advisory=None) -> dict:
    return {"decision": decision, "confidence": confidence, "served": served,
            "model": model, "metering": metering, "error": error,
            "probabilities": probabilities,
            "answers": answers or {_Q_BLOCKS: None, _Q_CHOICE: None, _Q_RISK: None},
            "merge_ready": merge_ready, "advisory": advisory}
def _prob(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) \
            or not 0 <= v <= 1:
        return None
    return float(v)
def _named(ans, kind: str, name: str):
    if not isinstance(ans, dict) or ans.get("type") != kind:
        return False
    return ans.get("name") in (None, name)
def _parse_predicate(ans) -> dict | None:
    if not _named(ans, "predicate", _Q_BLOCKS):
        return None
    p = _prob(ans.get("probability"))
    return None if p is None else {"probability": p}
def _parse_choice(ans) -> dict | None:
    if not _named(ans, "choice", _Q_CHOICE):
        return None
    choice, conf, probs = ans.get("choice"), ans.get("confidence"), ans.get("probabilities")
    if choice not in CHOICES or not isinstance(probs, list):
        return None
    c = _prob(conf)
    if c is None:
        return None
    table = {}
    for p in probs:
        if not isinstance(p, dict) or p.get("value") not in CHOICES:
            return None
        pv = _prob(p.get("probability"))
        if pv is None:
            return None
        table[p["value"]] = pv
    if set(table) != set(CHOICES):
        return None
    return {"choice": choice, "confidence": c, "table": table, "raw": probs}
def _parse_score(ans) -> dict | None:
    """Level probabilities arrive as a list (level order) or a ``{"0": p, ...}`` map."""
    if not _named(ans, "score", _Q_RISK):
        return None
    raw = ans.get("probabilities")
    if isinstance(raw, dict):
        try:
            items = [raw[str(i)] for i in range(len(RISK_LEVELS))]
        except KeyError:
            return None
        if len(raw) != len(RISK_LEVELS):
            return None
    elif isinstance(raw, list) and len(raw) == len(RISK_LEVELS):
        items = [x.get("probability") if isinstance(x, dict) else None for x in raw]
    else:
        return None
    probs = [_prob(x) for x in items]
    if any(x is None for x in probs):
        return None
    score = ans.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        return None
    # Expected level on a 1..N scale, derived from the level probabilities when they
    # carry mass (the model's own ``score`` is kept verbatim for display).
    total = sum(probs)
    level = sum(p * (i + 1) for i, p in enumerate(probs)) / total if total > 0 else None
    if level is None:
        return None
    return {"score": float(score), "level": level, "probs": probs, "raw": raw}
def _parse(body) -> dict | None:
    """Per-question parse. Returns ``{blocks_merge, merge_readiness, risk}`` (each dict|None)
    or None when the envelope itself is unusable."""
    answers = body.get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, list) or len(answers) != 3:
        return None
    return {_Q_BLOCKS: _parse_predicate(answers[0]),
            _Q_CHOICE: _parse_choice(answers[1]),
            _Q_RISK: _parse_score(answers[2])}
def _thresholds(rules: dict) -> tuple[float | None, float | None]:
    th = rules.get("thresholds") if isinstance(rules, dict) else None
    th = th if isinstance(th, dict) else {}
    out = []
    for key in ("decide_blocks_merge_max_p", "decide_risk_max_level"):
        v = th.get(key)
        ok = not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
        out.append(float(v) if ok else None)
    return out[0], out[1]
def decide_merge_ready(summary: dict, client=None, rules: dict | None = None,
                       timeout_s: float | None = None) -> dict:
    """Return ``{decision, confidence, served, model, metering, error, probabilities,
    answers, merge_ready, advisory}``.
    ``decision``/``confidence`` come from the choice question and are None unless all
    three answers parsed. ``client`` is an ``httpx.Client`` (tests inject a MockTransport
    one). Never raises; failure => ``decision`` None, ``served`` False, ``merge_ready`` False.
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
        payload = {"model": model, "input": state, "questions": _questions()}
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
        pred, ch, risk = parsed[_Q_BLOCKS], parsed[_Q_CHOICE], parsed[_Q_RISK]
        answers = {
            _Q_BLOCKS: pred and {"probability": pred["probability"]},
            _Q_CHOICE: ch and {"choice": ch["choice"], "confidence": ch["confidence"]},
            _Q_RISK: risk and {"score": risk["score"], "level": risk["level"]},
        }
        probabilities = {
            _Q_BLOCKS: pred["probability"] if pred else None,
            _Q_CHOICE: ch["raw"] if ch else None,
            _Q_RISK: risk["raw"] if risk else None,
        }
        bad = [k for k, v in parsed.items() if v is None]
        if bad:
            return _result(model=model, metering=metering, answers=answers,
                           probabilities=probabilities,
                           error="malformed response: " + ",".join(bad))
        max_p, max_level = _thresholds(rules)
        merge_ready = (max_p is not None and max_level is not None
                       and ch["choice"] == "merge_ready"
                       and pred["probability"] <= max_p
                       and risk["level"] <= max_level)
        advisory = {"merge_ready": merge_ready, "decision": ch["choice"],
                    "confidence": ch["confidence"],
                    "blocks_merge": {"probability": pred["probability"]},
                    "risk": {"score": risk["score"], "level": risk["level"],
                             "levels": list(RISK_LEVELS)},
                    "probabilities": probabilities}
        return _result(ch["choice"], ch["confidence"], True, model, metering, None,
                       probabilities, answers, merge_ready, advisory)
    except Exception as exc:  # advisory: never block the gate
        return _result(model=model, error=f"{type(exc).__name__}: {str(exc)[:160]}")
    finally:
        if owns_client and client is not None:
            try:
                client.close()
            except Exception:
                pass
