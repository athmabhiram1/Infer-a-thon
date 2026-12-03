import sys
sys.path.insert(0, "src")
from gate.model_registry import ALLOWED_MODELS


def test_registry_pins():
    assert ALLOWED_MODELS["embed"] == "BAAI/bge-m3"
    assert ALLOWED_MODELS["rerank"] == "BAAI/bge-reranker-v2-m3"


def test_guard_blocks_secret():
    sys.path.insert(0, "src")
    from guard.policy import evaluate
    d = evaluate("key AKIAIOSFODNN7EXAMPLE here", {})
    assert d["action"] == "block"


def test_no_hardcoded_thresholds_in_router():
    src = open("src/gate/router.py").read()
    assert "0.55" not in src and "BAAI/bge-m3" not in src
