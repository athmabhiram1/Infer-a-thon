"""M1 staged router + M2 freeze/leak — SIE-first. Direct HF forbidden in src/."""
from __future__ import annotations

ALLOWED_MODELS = {
    "embed": "BAAI/bge-m3",
    "rerank": "Qwen/Qwen3-Reranker-4B",
    "rerank_cheap_alt": "Qwen/Qwen3-Reranker-0.6B",
    "ner": "fastino/gliner2-large-v1",
    "pii_ner": "fastino/gliner2-large-v1",  # PII mode: same model, PII label set (no pii-redact on Serverless)
    "guard": "Qwen/Qwen3Guard-Gen-4B",
    "classify": "knowledgator/gliclass-instruct-large-v1.0",
    "decide": "fastino/GLiNER2.5-Decide",
    "narrate": "Qwen/Qwen3.5-4B",
    "remediate": "Qwen/Qwen3.8-27B-FP8",
}


def assert_allowed(hf_id: str) -> None:
    if hf_id not in ALLOWED_MODELS.values():
        raise ValueError(f"model not allowed: {hf_id}")


def models_from_rules(rules: dict) -> dict:
    """Project ``rules["models"]`` onto the allow-list. Deterministic.

    Returns ``{key: model_id}`` for every rules entry whose value is an
    allowed pin; raises ``ValueError`` on the first disallowed ID so a
    stray model can never slip into the gate path via config.
    """
    models = (rules or {}).get("models", {}) or {}
    out: dict = {}
    for key in sorted(models):
        val = models[key]
        if not val:
            continue
        assert_allowed(val)
        out[key] = val
    return out


def resolve_model(rules: dict, *keys: str) -> str:
    """First allowed model for ``keys`` in order. ``rules.yaml`` owns IDs."""
    models = (rules or {}).get("models", {}) or {}
    for key in keys:
        val = models.get(key)
        if val:
            assert_allowed(val)
            return val
    raise ValueError(f"no allowed model configured for keys: {list(keys)}")
