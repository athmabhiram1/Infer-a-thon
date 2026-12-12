"""Remediation LLM adapter: one real SIE ``chat_completions`` call.

Model id comes from ``rules.yaml`` (``models.remediate``). The client comes from
``make_client(purpose)`` in ``src/gate/sie_client.py``; nothing else from that
module is used, so internals may change. All failures (no SDK, no key, 503
timeout, empty reply) raise ``LLMUnavailable``; callers map that to
``status: "unavailable"``.

``complete(prompt, rules, client=None) -> {"text", "model", "metering"}``.
"""
from __future__ import annotations

import re

MAX_COMPLETION_TOKENS = 1500


class LLMUnavailable(RuntimeError):
    """The remediation model could not produce a usable reply."""


def _gate_imports():
    try:
        from src.gate import sie_client, metering  # type: ignore
    except ImportError:  # tests put ``src`` itself on sys.path
        from gate import sie_client, metering  # type: ignore
    return sie_client, metering


def model_id(rules: dict) -> str:
    mid = ((rules or {}).get("models") or {}).get("remediate")
    if not isinstance(mid, str) or not mid:
        raise LLMUnavailable("rules.yaml models.remediate is not configured")
    return mid


def _reply_text(res) -> str:
    """Pull assistant text from an OpenAI-style dict or SDK object."""
    def get(obj, key):
        if isinstance(obj, dict):
            return obj.get(key)
        return getattr(obj, key, None)

    choices = get(res, "choices")
    if isinstance(choices, (list, tuple)) and choices:
        content = get(get(choices[0], "message"), "content")
        if isinstance(content, str):
            return content
    for key in ("content", "text", "output"):
        val = get(res, key)
        if isinstance(val, str):
            return val
    return ""


def strip_reasoning(text: str) -> str:
    """Drop <think>...</think> blocks some Qwen models emit."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def complete(prompt: str, rules: dict, client=None) -> dict:
    mid = model_id(rules)
    try:
        sie_client, metering = _gate_imports()
        if client is None:
            client = sie_client.make_client("generate")
        res = client.chat_completions(
            mid, [{"role": "user", "content": prompt}],
            max_completion_tokens=MAX_COMPLETION_TOKENS, temperature=0,
        )
    except LLMUnavailable:
        raise
    except Exception as exc:  # SDK missing, auth, provisioning timeout, ...
        raise LLMUnavailable(f"{type(exc).__name__}: {str(exc)[:200]}") from None
    text = strip_reasoning(_reply_text(res))
    if not text:
        raise LLMUnavailable("empty model reply")
    try:
        meta = metering.request_metadata(res, model=mid, role="remediate")
    except Exception:
        meta = None
    return {"text": text, "model": mid, "metering": meta}


def extract_python(text: str) -> str:
    """Return the first fenced python block, else the whole text."""
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL)
    return (m.group(1) if m else text).strip() + "\n"
