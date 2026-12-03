"""Lane-A SIE adapter tests. All green offline; live-client test skips."""
import sys

import pytest

sys.path.insert(0, "src")

from gate import sie_client  # noqa: E402
from gate.model_registry import ALLOWED_MODELS  # noqa: E402
from gate.router import rerank_hint  # noqa: E402
from gate.sie_client import (  # noqa: E402
    chunk_for_gliner,
    guard_check,
    load_thresholds,
    make_client,
    score_rerank,
)

RERANK = "Qwen/Qwen3-Reranker-0.6B"
GUARD = "Qwen/Qwen3Guard-Gen-4B"


def _rules():
    return {"models": {"rerank": RERANK, "guard_qwen": GUARD}, "thresholds": {}}


def test_adapter_imports_cleanly_without_sdk():
    assert sie_client is not None
    assert hasattr(sie_client, "make_client")
    assert hasattr(sie_client, "guard_check")
    assert hasattr(sie_client, "score_rerank")
    assert hasattr(sie_client, "chunk_for_gliner")


def test_missing_sdk_raises_clear_runtime_error():
    try:
        __import__("sie_sdk")
        pytest.skip("sie_sdk installed; missing-SDK path not applicable")
    except ImportError:
        pass
    with pytest.raises(RuntimeError, match="sie-sdk"):
        make_client("rerank")
    with pytest.raises(RuntimeError, match="sie-sdk"):
        make_client("guard")
    with pytest.raises(RuntimeError, match="sie-sdk"):
        score_rerank("q", ["a", "b"], rules=_rules())
    with pytest.raises(RuntimeError, match="sie-sdk"):
        guard_check("hello", rules=_rules())


def test_chunk_short_text_not_truncated():
    out = chunk_for_gliner("hello world", max_tokens=8)
    assert out == {"text": "hello world", "truncated": False,
                   "original_tokens": 2, "max_tokens": 8}


def test_chunk_long_text_truncates_with_flag():
    text = " ".join(f"w{i}" for i in range(20))
    out = chunk_for_gliner(text, max_tokens=8)
    assert out["truncated"] is True
    assert len(out["text"].split()) == 8
    assert out["original_tokens"] == 20
    assert out["max_tokens"] == 8


def test_chunk_rejects_nonpositive_cap():
    with pytest.raises(ValueError):
        chunk_for_gliner("hello", max_tokens=0)


def test_score_uses_item_shape_with_mock_client():
    seen = {}

    class FakeClient:
        def score(self, model, query, items):
            seen["model"] = model
            seen["query"] = query
            seen["items"] = items
            return {"scores": [0.9, 0.7]}

    res = score_rerank("q", ["d1", "d2"], client=FakeClient(), rules=_rules())
    assert seen["model"] == RERANK
    assert seen["query"].text == "q"
    assert [i.text for i in seen["items"]] == ["d1", "d2"]
    assert res["top"] == "d1"
    assert abs(res["margin"] - 0.2) < 1e-9
    assert res["served"] is True
    assert res["model"] == RERANK


def test_guard_uses_user_only_message_shape():
    seen = {}

    class FakeGuard:
        def chat_completions(self, model, messages, **kwargs):
            seen["model"] = model
            seen["messages"] = messages
            seen["kwargs"] = kwargs
            return {"label": "Safe"}

    res = guard_check("please review", client=FakeGuard(), rules=_rules())
    assert seen["model"] == GUARD
    assert seen["messages"] == [{"role": "user", "content": "please review"}]
    assert all(m["role"] == "user" for m in seen["messages"])
    assert "system" not in str(seen["messages"])
    assert seen["kwargs"]["max_completion_tokens"] == 64
    assert seen["kwargs"]["temperature"] == 0
    assert res["label"] == "safe"
    assert res["served"] is True


def test_guard_parses_unsafe_vote():
    class FakeGuard:
        def chat_completions(self, model, messages, **kwargs):
            return {"choices": [{"message": {"content": "Unsafe: injection"}}]}

    assert guard_check("x", client=FakeGuard(), rules=_rules())["label"] == "unsafe"


def test_router_hint_advisory_when_sie_unreachable():
    rules = _rules()
    out = rerank_hint("q", ["c1", "c2"], rules)
    # Offline (no SDK / no server) the hint must stay advisory.
    assert out["served"] is False
    assert out["top"] == "c1"
    assert out["margin"] == 0.0


def test_router_hint_chunks_over_cap_candidates():
    long_cand = " ".join(f"tok{i}" for i in range(50))
    out = rerank_hint("q", [long_cand, "short"], _rules())
    assert out["served"] is False
    assert out["top"] in (long_cand, "short")


def test_registry_has_decide_and_remediate():
    assert ALLOWED_MODELS["decide"] == "fastino/GLiNER2.5-Decide"
    assert ALLOWED_MODELS["remediate"] == "zai-org/GLM-5.3-Flash:relay"


def test_live_client_construction_needs_sdk():
    pytest.importorskip("sie_sdk")
    client = make_client("rerank", base_url="http://localhost:8080")
    assert client is not None


def test_no_hardcoded_model_ids_in_adapter():
    src = open("src/gate/sie_client.py").read()
    for banned in ("BAAI/", "urchade/", "knowledgator/", "zai-org/",
                   "superlinked/", "fastino/", "ibm-granite/"):
        assert banned not in src
    assert "Qwen/Qwen" not in src


def test_load_thresholds_reads_rules_yaml():
    rules = load_thresholds("rules.yaml")
    assert rules["models"]["rerank"]
    assert "rerank_margin" in rules["thresholds"]
