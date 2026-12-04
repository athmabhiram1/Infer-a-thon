from __future__ import annotations

from dataclasses import dataclass

import pytest

from scripts.sie_live_demo import (
    DEMO_CANDIDATES,
    DEMO_QUERY,
    safe_error,
    score_demo,
)


@dataclass(frozen=True)
class FakeItem:
    text: str


class FakeClient:
    def __init__(self, result: object) -> None:
        self.result = result
        self.arguments: tuple[str, FakeItem, list[FakeItem]] | None = None

    def score(self, model: str, query: FakeItem, items: list[FakeItem]) -> object:
        self.arguments = (model, query, items)
        return self.result


def test_score_demo_uses_configured_model_item_objects_and_sanitizes_metadata() -> None:
    client = FakeClient(
        {
            "scores": [0.31, 0.92],
            "request": {
                "id": "req-7",
                "served_by": "remote",
                "credits_debited": 1,
                "cost_usd": 0.0,
                "untrusted_secret": "must not print",
            },
        }
    )

    result = score_demo(client, FakeItem, "Qwen/Qwen3-Reranker-0.6B")

    assert client.arguments == (
        "Qwen/Qwen3-Reranker-0.6B",
        FakeItem(text=DEMO_QUERY),
        [FakeItem(text=text) for text in DEMO_CANDIDATES],
    )
    assert result == {
        "model": "Qwen/Qwen3-Reranker-0.6B",
        "scores": [0.31, 0.92],
        "ranked_candidates": [
            {"rank": 1, "candidate": DEMO_CANDIDATES[1], "score": 0.92},
            {"rank": 2, "candidate": DEMO_CANDIDATES[0], "score": 0.31},
        ],
        "request": {"id": "req-7", "served_by": "remote", "credits_debited": 1},
    }


def test_score_demo_omits_absent_metadata_and_rejects_malformed_scores() -> None:
    result = score_demo(FakeClient({"scores": [0.5, 0.2]}), FakeItem, "model")
    assert "request" not in result

    with pytest.raises(ValueError, match="malformed"):
        score_demo(FakeClient({"scores": [0.5]}), FakeItem, "model")


def test_safe_error_redacts_configured_api_key() -> None:
    secret = "sie_secret_test_value"
    message = safe_error(RuntimeError(f"network failed: {secret}"), secret)
    assert secret not in message
    assert "[REDACTED]" in message
