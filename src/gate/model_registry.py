"""M1 staged router + M2 freeze/leak — SIE-first. Direct HF forbidden in src/."""
from __future__ import annotations

ALLOWED_MODELS = {
    "embed": "BAAI/bge-m3",
    "rerank": "Qwen/Qwen3-Reranker-0.6B",
    "rerank_local_alt": "BAAI/bge-reranker-v2-m3",
    "ner": "urchade/gliner_multi-v2.1",
    "guard": "Qwen/Qwen3Guard-Gen-4B",
    "classify": "knowledgator/gliclass-instruct-large-v1.0",
    "classify_local_alt": "knowledgator/gliclass-large-v3.0",
    "decide": "fastino/GLiNER2.5-Decide",
    "redact": "superlinked/pii-redact",
    "narrate": "Qwen/Qwen3.5-4B",
    "remediate": "zai-org/GLM-5.3-Flash:relay",  # Serverless REQUIRES :relay suffix; never combine with remote=forbid
}


def assert_allowed(hf_id: str) -> None:
    if hf_id not in ALLOWED_MODELS.values():
        raise ValueError(f"model not allowed: {hf_id}")
