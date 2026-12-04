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
