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

import os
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

from .model_registry import assert_allowed

LOCAL_DEFAULT_URL = "http://localhost:8080"

# Purposes that generate/extract text (never relayed). Embed/rerank/score
# must NEVER appear here — they fail if forbid is set.
_FORBID_PURPOSES = frozenset({"generate", "extract", "guard", "classify", "narrate", "redact"})


@dataclass(frozen=True)
class _OfflineItem:
    """Wordless stand-in used ONLY for injected-mock shape tests when the
    real SDK is absent. Never touches the network; never used for real calls."""

    text: str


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


def _coerce_scores(res) -> list:
    if res is None:
        return []
    if isinstance(res, dict):
        for key in ("scores", "data", "values"):
            vals = res.get(key)
            if isinstance(vals, (list, tuple)):
                return [float(v) for v in vals]
        return []
    if isinstance(res, (list, tuple)):
        return [float(v) for v in res]
    vals = getattr(res, "scores", None)
    if isinstance(vals, (list, tuple)):
        return [float(v) for v in vals]
    return []


def score_rerank(query: str, docs: list, client=None, rules: dict | None = None,
                 model: str | None = None) -> dict:
    """Rerank docs for query via score(). Advisory signal; caller decides.

    Returns ``{"scores", "top", "margin", "served", "model"}``.
    Requires the SDK unless an injected client is supplied (tests).
    """
    docs = list(docs or [])
    if rules is None:
        rules = load_thresholds()
    model_id = model or _resolve_model(rules, "rerank")
    assert_allowed(model_id)
    if not docs:
        return {"scores": [], "top": None, "margin": 0.0, "served": False, "model": model_id}
    if client is None:
        cls = _require_sdk()
        client = make_client("rerank")
        item_cls = _RealItem if _RealItem is not None else Item
        _ = cls  # keep linter honest; make_client already required the SDK
    else:
        item_cls = Item
    res = client.score(model_id, item_cls(text=query), [item_cls(text=d) for d in docs])
    scores = _coerce_scores(res)
    if not scores:
        return {"scores": [], "top": None, "margin": 0.0, "served": False, "model": model_id}
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    top = docs[order[0]] if order[0] < len(docs) else None
    margin = (scores[order[0]] - scores[order[1]]) if len(scores) >= 2 else 0.0
    return {"scores": scores, "top": top, "margin": float(margin),
            "served": True, "model": model_id}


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


def guard_check(text: str, client=None, rules: dict | None = None,
                model: str | None = None) -> dict:
    """Generative guard vote via chat_completions. User message ONLY.

    Fixed call shape: single user message, ``max_completion_tokens=64``,
    ``temperature=0``. Returns ``{"label", "raw", "served", "model"}``.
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
    out = _guard_text(res).strip()
    low = out.lower()
    if "unsafe" in low:
        label = "unsafe"
    elif "controversial" in low or "undecided" in low:
        label = "controversial"
    elif "safe" in low:
        label = "safe"
    else:
        label = "unparsed"
    return {"label": label, "raw": res, "served": True, "model": model_id}
