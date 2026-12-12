"""SIE adapter — the only SIE seam for Lane A (M1 rerank + guard vote).

All inference goes through ``sie_sdk``. The module imports cleanly with AND
without ``sie_sdk`` installed: constructing a real client (or calling a
wrapper without an injected client) raises ``RuntimeError`` with a clear
message — never a silent fallback to non-SIE inference.

Client roles (BUILD_RULES binding):
- ``remote="forbid"`` (``X-SIE-Remote: forbid``) is set ONLY on
  generation/extraction clients. Embed/rerank/score clients never set it.
- Local vs Serverless is chosen by env: ``SIE_BASE_URL`` wins; otherwise a
  set ``SIE_API_KEY`` means Serverless defaults; otherwise local default.
- Model IDs and thresholds come from ``rules.yaml`` via ``load_thresholds``
  and are validated against ``model_registry``. None are hardcoded here.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - PyYAML required in requirements
    yaml = None  # type: ignore

try:
    from sie_sdk import SIEClient as _RealSIEClient  # type: ignore
    from sie_sdk.types import Item as _RealItem  # type: ignore
    _SIE_AVAILABLE = True
except Exception:
    _RealSIEClient = None  # type: ignore
    _RealItem = None  # type: ignore
    _SIE_AVAILABLE = False

from .metering import request_metadata
from .model_registry import assert_allowed

LOCAL_DEFAULT_URL = "http://localhost:8080"

# Purposes that generate/extract text (never relayed). Embed/rerank/score
# must NEVER appear here — they fail if forbid is set.
_FORBID_PURPOSES = frozenset({"generate", "extract", "guard", "classify", "narrate", "redact"})


class _OfflineItem(dict):
    """Stand-in used ONLY for injected-mock shape tests when the real SDK is
    absent. Never touches the network; never used for real calls.

    ``sie_sdk.types.Item`` is a TypedDict, so ``Item(text=...)`` is a plain
    dict. This mirrors that shape (``item["text"]``) so offline behaviour
    matches the SDK; ``.text``/``.id`` stay for older attribute readers.
    """

    def __init__(self, text: str, id: str | None = None) -> None:
        super().__init__(text=text)
        if id is not None:
            self["id"] = id

    @property
    def text(self) -> str:
        return self["text"]

    @property
    def id(self) -> str | None:
        return self.get("id")


# Public Item: real SDK type when installed, offline shape otherwise.
Item = _RealItem if _SIE_AVAILABLE else _OfflineItem


def load_thresholds(path: str = "rules.yaml") -> dict:
    """Load model IDs + thresholds. Single source of truth; never hardcoded."""
    if yaml is None:
        raise RuntimeError("PyYAML is required to read rules.yaml (pip install pyyaml)")
    with open(path) as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise RuntimeError(f"invalid rules file (expected mapping): {path}")
    return data


def _default_base_url() -> str | None:
    """Env-selected endpoint. None means Serverless SDK defaults."""
    explicit = os.environ.get("SIE_BASE_URL")
    if explicit:
        return explicit
    if os.environ.get("SIE_API_KEY"):
        return None
    return LOCAL_DEFAULT_URL


def _served_by_from(res) -> str | None:
    """Extract routing observability only when the SDK provides it.

    Reads ``result["request"]["served_by"]``; absent/malformed ==> None.
    Never fabricate a value — offline or mock results report null.
    """
    metadata = request_metadata(res) or {}
    served_by = metadata.get("served_by")
    return served_by if isinstance(served_by, str) and served_by else None


def _request_metadata(res, model: str | None = None, role: str | None = None) -> dict | None:
    """Copy provider-returned metering fields from one SIE response.

    ``model`` and ``role`` come from the calling code, never from the provider.
    """
    return request_metadata(res, model=model, role=role)


def describe_endpoint() -> dict:
    """Env-selected endpoint description. No network, no SDK needed.

    Returns ``{"mode", "base_url"}`` where mode is one of
    ``explicit`` (SIE_BASE_URL set), ``serverless`` (API key default),
    ``local-default`` (localhost fallback).
    """
    explicit = os.environ.get("SIE_BASE_URL")
    if explicit:
        return {"mode": "explicit", "base_url": explicit}
    if os.environ.get("SIE_API_KEY"):
        return {"mode": "serverless", "base_url": None}
    return {"mode": "local-default", "base_url": LOCAL_DEFAULT_URL}


def wait_for_capacity(client, rules: dict | None = None,
                      timeout_s: int | None = None, gpu: str | None = None) -> dict:
    """Wait via the SDK's own ``wait_for_capacity`` only. Offline-safe.

    Timeout resolves: explicit arg > ``rules["demo"]["provision_timeout_s"]``
    > bundled fallback. Returns ``{"ok", "timeout_s", "reason", "served_by"}``
    with ``served_by`` always None (a wait emits no routing). Never raises
    for a missing method/unreachable server — reports ``ok: False``.
    Only ever calls ``client.wait_for_capacity``; no other SIE method.
    """
    if timeout_s is None:
        try:
            if rules is None:
                rules = load_thresholds()
            timeout_s = int((rules or {}).get("demo", {}).get(
                "provision_timeout_s", 900))
        except Exception:
            timeout_s = 900
    try:
        timeout_s = int(timeout_s)
    except Exception:
        timeout_s = 900
    if timeout_s <= 0:
        timeout_s = 900
    fn = getattr(client, "wait_for_capacity", None) if client is not None else None
    if not callable(fn):
        return {"ok": False, "timeout_s": timeout_s,
                "reason": "unsupported", "served_by": None}
    try:
        import inspect

        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            params = {}
        if "gpu" in params:
            # Real SDK (0.11.x): wait_for_capacity(gpu, *, model=None,
            # timeout_s=None, poll_interval_s=5.0). Without ``model`` it only
            # polls the gateway /health worker count (a gateway endpoint is
            # required); it does NOT load any model. Use ``warm_model`` for that.
            fn(gpu or "l4", timeout_s=timeout_s)
        else:
            fn(provision_timeout_s=timeout_s)
    except Exception as exc:
        return {"ok": False, "timeout_s": timeout_s,
                "reason": f"{type(exc).__name__}: {exc}", "served_by": None}
    return {"ok": True, "timeout_s": timeout_s,
            "reason": None, "served_by": None}


def _require_sdk():
    if _RealSIEClient is None or not _SIE_AVAILABLE:
        raise RuntimeError(
            "sie-sdk is not installed (pip install sie-sdk): "
            "SIE-native path unavailable, refusing non-SIE fallback."
        )
    return _RealSIEClient


def make_client(purpose: str = "rerank", base_url: str | None = None):
    """Build a role-scoped client. Forbid flag only for generate/extract."""
    cls = _require_sdk()
    url = base_url if base_url is not None else _default_base_url()
    forbid = purpose in _FORBID_PURPOSES
    try:
        if url is not None:
            return cls(url, remote="forbid") if forbid else cls(url)
        return cls(remote="forbid") if forbid else cls()
    except TypeError as exc:
        raise RuntimeError(f"could not construct SIE client for {purpose!r}: {exc}")


def _resolve_model(rules: dict, *keys: str) -> str:
    models = (rules or {}).get("models", {})
    for key in keys:
        val = models.get(key)
        if val:
            assert_allowed(val)
            return val
    raise ValueError(f"no allowed model configured for keys: {list(keys)}")


def chunk_for_gliner(text: str, max_tokens: int = 512) -> dict:
    """Truncate text to a token cap. Pure-python, works offline.

    Token estimate = whitespace words. Returns
    ``{"text", "truncated", "original_tokens", "max_tokens"}`` where
    ``truncated`` is True iff input exceeded the cap.
    """
    cap = int(max_tokens)
    if cap <= 0:
        raise ValueError(f"max_tokens must be positive, got {max_tokens!r}")
    words = (text or "").split()
    if len(words) <= cap:
        return {"text": text or "", "truncated": False,
                "original_tokens": len(words), "max_tokens": cap}
    return {"text": " ".join(words[:cap]), "truncated": True,
            "original_tokens": len(words), "max_tokens": cap}


def _coerce_score_value(value: object) -> float | None:
    """Read one finite score from a scalar or documented ScoreEntry mapping."""
    if isinstance(value, dict):
        value = value.get("score")
    if isinstance(value, bool):
        return None
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return score if math.isfinite(score) else None


def _coerce_score_sequence(values: object) -> list[float]:
    """Return a complete finite score sequence, or no scores when malformed."""
    if not isinstance(values, (list, tuple)):
        return []
    scores: list[float] = []
    for value in values:
        score = _coerce_score_value(value)
        if score is None:
            return []
        scores.append(score)
    return scores


def _raw_scores(res) -> object:
    if res is None:
        return None
    if isinstance(res, dict):
        for key in ("scores", "data", "values"):
            vals = res.get(key)
            if isinstance(vals, (list, tuple)):
                return vals
        return None
    if isinstance(res, (list, tuple)):
        return res
    return getattr(res, "scores", None)


def _coerce_scores(res, item_ids: list[str] | None = None) -> list[float]:
    """Return scores aligned to the INPUT order of the scored items.

    The SDK returns ``ScoreEntry`` rows sorted by relevance (descending), each
    carrying the ``item_id`` supplied on the request item. When entries carry
    ids and ``item_ids`` is given, scores are re-aligned by id; unknown,
    duplicate, or missing ids make the whole response malformed (no scores).
    Bare numeric sequences are taken positionally.
    """
    raw = _raw_scores(res)
    if not isinstance(raw, (list, tuple)):
        return []
    scores = _coerce_score_sequence(raw)
    if not scores:
        return []
    has_ids = [isinstance(v, dict) and "item_id" in v for v in raw]
    if item_ids is None or not any(has_ids):
        return scores
    if not all(has_ids):
        return []
    by_id: dict[str, float] = {}
    for entry, score in zip(raw, scores):
        item_id = entry.get("item_id")
        if not isinstance(item_id, str) or item_id in by_id:
            return []
        by_id[item_id] = score
    if set(by_id) != set(item_ids):
        return []
    return [by_id[item_id] for item_id in item_ids]

def score_rerank(query: str, docs: list, client=None, rules: dict | None = None,
                 model: str | None = None) -> dict:
    """Rerank docs for query via score(). Advisory signal; caller decides.

    Returns ``{"scores", "top", "margin", "served", "served_by", "model"}``.
    ``served_by`` mirrors ``result["request"]["served_by"]`` when the SDK
    provides it, else None — never fabricated. Requires the SDK unless an
    injected client is supplied (tests).
    """
    docs = list(docs or [])
    if rules is None:
        rules = load_thresholds()
    model_id = model or _resolve_model(rules, "rerank")
    assert_allowed(model_id)
    if not docs:
        return {"scores": [], "top": None, "margin": 0.0, "served": False,
                "served_by": None, "model": model_id}
    if client is None:
        cls = _require_sdk()
        client = make_client("rerank")
        item_cls = _RealItem if _RealItem is not None else Item
        _ = cls  # keep linter honest; make_client already required the SDK
    else:
        item_cls = Item
    item_ids = [f"item-{i}" for i in range(len(docs))]
    res = client.score(
        model_id,
        item_cls(text=query),
        [item_cls(text=d, id=item_id) for d, item_id in zip(docs, item_ids)],
    )
    request = _request_metadata(res, model_id, "rerank")
    scores = _coerce_scores(res, item_ids)
    if not scores or len(scores) != len(docs):
        return {"scores": [], "top": None, "margin": 0.0, "served": False,
                "served_by": None, "model": model_id, "request": request}
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    top = docs[order[0]] if order[0] < len(docs) else None
    margin = (scores[order[0]] - scores[order[1]]) if len(scores) >= 2 else 0.0
    return {"scores": scores, "top": top, "margin": float(margin),
            "served": True, "served_by": _served_by_from(res), "model": model_id,
            "request": request}


def _guard_text(res) -> str:
    if isinstance(res, dict):
        for key in ("label", "content", "text", "output"):
            val = res.get(key)
            if isinstance(val, str) and val.strip():
                return val
        choices = res.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                msg = first.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                    return msg["content"]
                for key in ("content", "text"):
                    if isinstance(first.get(key), str):
                        return first[key]
    text = getattr(res, "content", None)
    if isinstance(text, str) and text.strip():
        return text
    return str(res)


_SAFETY_LINE = re.compile(r"safety\s*:\s*(safe|unsafe|controversial)", re.IGNORECASE)
_CATEGORIES_LINE = re.compile(r"categories\s*:\s*(.*)", re.IGNORECASE)
_BARE_LABEL = re.compile(r"(safe|unsafe|controversial)", re.IGNORECASE)


def parse_guard_output(content: str) -> dict:
    """Parse Qwen3Guard-Gen prompt-moderation text. Fail closed.

    Native shape (SIE model card / superlinked.com/guardrails)::

        Safety: Unsafe
        Categories: Violent

    First line is ``Safety: Safe|Unsafe|Controversial``; an optional second
    line is ``Categories: <comma list>`` (``None`` when safe). A bare single
    label is also accepted. Anything else, including a Safe verdict that
    lists categories, extra lines, or ambiguous text, is ``unparsed`` and the
    caller must treat it as NOT safe.
    """
    lines = [ln.strip() for ln in (content or "").strip().splitlines() if ln.strip()]
    unparsed = {"label": "unparsed", "categories": []}
    if not lines or len(lines) > 2:
        return unparsed
    head = _SAFETY_LINE.fullmatch(lines[0]) or _BARE_LABEL.fullmatch(lines[0])
    if head is None:
        return unparsed
    label = head.group(1).casefold()
    categories: list[str] = []
    if len(lines) == 2:
        cat = _CATEGORIES_LINE.fullmatch(lines[1])
        if cat is None:
            return unparsed
        categories = [c.strip() for c in cat.group(1).split(",")
                      if c.strip() and c.strip().casefold() != "none"]
    if label == "safe" and categories:
        return unparsed
    return {"label": label, "categories": categories}


def guard_check(text: str, client=None, rules: dict | None = None,
                model: str | None = None) -> dict:
    """Generative guard vote via chat_completions. User message ONLY.

    The text is sent verbatim as the single user message: Qwen3Guard-Gen's own
    chat template wraps it in the moderation prompt, so any extra instruction
    wrapper would be moderated as content and confuse the verdict. Fixed call
    shape: ``max_completion_tokens=64``, ``temperature=0``. Returns
    ``{"label", "categories", "raw", "served", "served_by", "model"}``;
    ``label`` is one of safe/unsafe/controversial/unparsed (unparsed = not
    safe). ``served_by`` comes from ``result["request"]`` or None.
    Requires the SDK unless an injected client is supplied (tests).
    """
    if rules is None:
        rules = load_thresholds()
    model_id = model or _resolve_model(rules, "guard_qwen", "guard")
    assert_allowed(model_id)
    if client is None:
        client = make_client("guard")
    messages = [{"role": "user", "content": text}]
    res = client.chat_completions(
        model_id, messages, max_completion_tokens=64, temperature=0
    )
    parsed = parse_guard_output(_guard_text(res))
    return {"label": parsed["label"], "categories": parsed["categories"],
            "raw": res, "served": True,
            "served_by": _served_by_from(res), "model": model_id}

# --- model warming -----------------------------------------------------------

WARM_KINDS = ("encode", "score", "extract", "chat", "guard")
_WARM_LABELS = ["person", "email", "api key"]


def warm_model(client, kind: str, model_id: str, timeout_s: float = 900) -> dict:
    """Load ``model_id`` by issuing one tiny REAL call of the kind /gate uses.

    The SDK's ``wait_for_capacity(gpu, model=...)`` only ever issues an
    ``encode`` warmup, so it cannot warm a reranker, extractor or chat model.
    Every call here passes ``wait_for_capacity=True`` and
    ``provision_timeout_s=timeout_s`` (SDK retries 503 PROVISIONING /
    MODEL_LOADING with Retry-After). Raises on failure; never fabricates.
    Returns ``{"model", "kind", "request"}`` with sanitized request metadata.
    """
    if kind not in WARM_KINDS:
        raise ValueError(f"unknown warm kind {kind!r}; expected one of {WARM_KINDS}")
    assert_allowed(model_id)
    item_cls = Item
    wait = {"wait_for_capacity": True, "provision_timeout_s": float(timeout_s)}
    if kind == "encode":
        res = client.encode(model_id, item_cls(text="warmup"), **wait)
    elif kind == "score":
        res = client.score(
            model_id, item_cls(text="warmup query"),
            [item_cls(text="warmup document", id="item-0")], **wait)
    elif kind == "extract":
        res = client.extract(
            model_id, item_cls(text="Contact alice@example.com"),
            labels=list(_WARM_LABELS), **wait)
    else:  # chat / guard: user-message-only, tiny output
        res = client.chat_completions(
            model_id, [{"role": "user", "content": "warmup"}],
            max_completion_tokens=8, temperature=0, **wait)
    return {"model": model_id, "kind": kind, "request": _request_metadata(res)}