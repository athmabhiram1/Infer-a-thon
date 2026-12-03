"""M1 staged router + M2 freeze/leak — SIE-first. Direct HF forbidden in src/."""
from __future__ import annotations

ALLOWED_MODELS = {
    "embed": "BAAI/bge-m3",
    "rerank": "BAAI/bge-reranker-v2-m3",
    "ner": "urchade/gliner_multi-v2.1",
    "guard": "Qwen/Qwen3Guard-Gen-4B",
    "classify": "knowledgator/gliclass-large-v3",
    "redact": "superlinked/pii-redact",
    "narrate": "Qwen/Qwen3.5-4B",
}


def assert_allowed(hf_id: str) -> None:
    if hf_id not in ALLOWED_MODELS.values():
        raise ValueError(f"model not allowed: {hf_id}")
