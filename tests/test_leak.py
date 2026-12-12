"""Offline tests for src/freezer/leak.py using an injected stand-in client."""
from __future__ import annotations

import hashlib
import json
import math
import re

import pytest

from src.freezer import leak

EVAL = leak.load_eval_set("evals/leak/eval_set.jsonl")
CASES = [json.loads(l) for l in open("evals/leak/cases.jsonl", encoding="utf-8") if l.strip()]
DIM = 256


def _text(item):
    """Real SDK Item is a TypedDict; offline stand-in has .text."""
    return item["text"] if isinstance(item, dict) else item.text


class HashEmbedClient:
    """Test-only bag-of-identifiers embedder. Not a model; no network."""

    def __init__(self, request=None):
        self.calls = []
        self.request = request

    def encode(self, model, items):
        self.calls.append((model, list(items)))
        out = []
        for it in items:
            vec = [0.0] * DIM
            for tok in re.findall(r"[A-Za-z]{3,}", _text(it).lower()):
                vec[int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM] += 1.0
            row = {"dense": vec}
            if self.request is not None:
                row["request"] = self.request
            out.append(row)
        return out


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_cases_match_expected_verdict(case):
    client = HashEmbedClient()
    r = leak.leak_scan(case["patch"], EVAL, client=client, rules={"thresholds": {"leak_cosine": 0.92}})
    assert r["verdict"] == case["expect"], r
    assert set(r) >= {"leak_score", "verdict", "evidence", "metering"}


def test_fixture_has_enough_varied_cases():
    assert len(CASES) >= 6
    assert {c["expect"] for c in CASES} == {"clean", "contaminated"}
    assert all(e.get("synthetic") is True for e in EVAL)


def test_verbatim_hit_needs_no_sie_and_skips_encode():
    client = HashEmbedClient()
    verb = next(c for c in CASES if c["id"] == "C5-verbatim-test-string")
    r = leak.leak_scan(verb["patch"], EVAL, client=client)
    assert r["verdict"] == "contaminated" and r["reason"] == "verbatim_match"
    assert r["evidence"][0]["type"] == "verbatim_test_string" and r["evidence"][0]["eval_id"] == "SYN-002"
    assert client.calls == []


def test_near_duplicate_scores_above_threshold_with_evidence():
    case = next(c for c in CASES if c["id"] == "C3-near-dup-ratelimit")
    r = leak.leak_scan(case["patch"], EVAL, client=HashEmbedClient())
    assert r["leak_score"] > 0.92
    assert r["evidence"][0] == {"type": "cosine", "eval_id": "SYN-001",
                                "against": "golden_patch", "score": r["leak_score"]}
    assert r["reason"] == "semantic_near_duplicate"


def test_encode_uses_embed_model_and_item_objects_batched():
    client = HashEmbedClient()
    clean = next(c for c in CASES if c["id"] == "C1-clean-health")
    leak.leak_scan(clean["patch"], EVAL, client=client, rules={"models": {"embed": "BAAI/bge-m3"}})
    assert len(client.calls) == 1
    model, items = client.calls[0]
    assert model == "BAAI/bge-m3"
    assert all(isinstance(_text(i), str) for i in items)


def test_threshold_comes_from_rules():
    case = next(c for c in CASES if c["id"] == "C3-near-dup-ratelimit")
    r = leak.leak_scan(case["patch"], EVAL, client=HashEmbedClient(), rules={"thresholds": {"leak_cosine": 1.0}})
    assert r["verdict"] == "clean" and r["threshold"] == 1.0


def test_rules_yaml_defines_leak_cosine():
    import yaml
    rules = yaml.safe_load(open("rules.yaml", encoding="utf-8"))
    assert rules["thresholds"]["leak_cosine"] == 0.92


def test_long_diff_is_chunked_client_side():
    big = "\n".join(f"+line_{i} = compute_something_{i}(argument_value)" for i in range(400))
    client = HashEmbedClient()
    leak.leak_scan(big, EVAL, client=client)
    assert len(leak.chunk_text(big)) > 1
    assert all(len(_text(i)) <= leak.CHUNK_CHARS for i in client.calls[0][1])
    n_patch = len(client.calls[0][1]) - sum(len(leak.chunk_text(leak._added_text(e["golden_patch"]))) + len(leak.chunk_text(e["prompt"])) for e in EVAL)
    assert 1 < n_patch <= leak.MAX_PATCH_CHUNKS


def test_metering_is_sanitized_and_never_fabricated():
    req = {"served_by": "local", "credits_debited": 0.001, "usage": {"input_tokens": 12, "secret": "x"}, "junk": "drop"}
    clean = next(c for c in CASES if c["id"] == "C1-clean-health")
    r = leak.leak_scan(clean["patch"], EVAL, client=HashEmbedClient(request=req))
    assert r["metering"] == [{
        "served_by": "local", "credits_debited": 0.001, "usage": {"input_tokens": 12},
        "model": "BAAI/bge-m3", "role": "embed",
    }]
    r2 = leak.leak_scan(clean["patch"], EVAL, client=HashEmbedClient())
    assert r2["metering"] == []


class Boom:
    def encode(self, model, items):
        raise RuntimeError("upstream 503 key=SECRETKEY")


class Fixed:
    def __init__(self, result):
        self.result = result

    def encode(self, model, items):
        return self.result


@pytest.mark.parametrize("client", [
    Boom(),
    Fixed(None),
    Fixed([]),
    Fixed([{"dense": [1.0]}]),  # count mismatch
    Fixed({"nothing": 1}),
])
def test_fail_closed_on_encode_error_or_malformed(client, monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", "SECRETKEY")
    clean = next(c for c in CASES if c["id"] == "C1-clean-health")
    r = leak.leak_scan(clean["patch"], EVAL, client=client)
    assert r["verdict"] == "contaminated" and r["reason"] == "leak_scan_error"
    assert r["leak_score"] is None
    assert "SECRETKEY" not in json.dumps(r)


def test_fail_closed_on_nonfinite_and_zero_vectors():
    clean = next(c for c in CASES if c["id"] == "C1-clean-health")

    class Bad:
        def __init__(self, v):
            self.v = v

        def encode(self, model, items):
            return [{"dense": self.v} for _ in items]

    for v in ([float("nan")] * 4, [0.0] * 4, []):
        r = leak.leak_scan(clean["patch"], EVAL, client=Bad(v))
        assert r["verdict"] == "contaminated" and r["reason"] == "leak_scan_error"


def test_fail_closed_without_sdk_or_client(monkeypatch):
    monkeypatch.setattr(leak, "make_client", None)
    clean = next(c for c in CASES if c["id"] == "C1-clean-health")
    assert leak.leak_scan(clean["patch"], EVAL)["reason"] == "leak_scan_error"


def test_empty_eval_set_or_bad_input_fails_closed():
    assert leak.leak_scan("+x", [], client=HashEmbedClient())["verdict"] == "contaminated"
    assert leak.leak_scan(None, EVAL, client=HashEmbedClient())["verdict"] == "contaminated"


def test_cosine_basics():
    assert math.isclose(leak.cosine([1, 0], [1, 0]), 1.0)
    assert math.isclose(leak.cosine([1, 0], [0, 1]), 0.0)
    with pytest.raises(ValueError):
        leak.cosine([1], [1, 2])
