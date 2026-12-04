from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.sie_live_demo import (
    DEMO_CANDIDATES,
    DEMO_QUERY,
    safe_error,
    score_demo,
)


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class FakeItem:
    text: str
    id: str | None = None


class FakeClient:
    def __init__(self, result: object) -> None:
        self.result = result
        self.arguments: tuple[str, FakeItem, list[FakeItem]] | None = None

    def score(self, model: str, query: FakeItem, items: list[FakeItem]) -> object:
        self.arguments = (model, query, items)
        return self.result


def test_direct_script_invocation_reaches_missing_api_key_handling() -> None:
    environment = os.environ.copy()
    environment["SIE_API_KEY"] = "PASTE-TEST-KEY"

    result = subprocess.run(
        [sys.executable, "scripts/sie_live_demo.py"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 1
    assert "FAIL: SIE_API_KEY missing or still placeholder" in result.stdout
    assert "ModuleNotFoundError" not in result.stderr


def test_score_demo_uses_configured_model_item_objects_and_sanitizes_metadata() -> None:
    client = FakeClient(
        {
            "scores": [
                {"item_id": "candidate-2", "score": 0.92, "rank": 0},
                {"item_id": "candidate-1", "score": 0.31, "rank": 1},
            ],
            "request": {
                "id": "req-7",
                "served_by": "remote",
                "credits_debited": 1,
                "cost_usd": 0.0,
                "usage": {
                    "input_tokens": 12,
                    "output_tokens": 4,
                    "debug_echo": {
                        "nested": "must not print",
                        "message": "must not print",
                    },
                },
                "untrusted_secret": "must not print",
            },
        }
    )

    result = score_demo(client, FakeItem, "Qwen/Qwen3-Reranker-0.6B")

    assert client.arguments == (
        "Qwen/Qwen3-Reranker-0.6B",
        FakeItem(text=DEMO_QUERY),
        [
            FakeItem(text=DEMO_CANDIDATES[0], id="candidate-1"),
            FakeItem(text=DEMO_CANDIDATES[1], id="candidate-2"),
        ],
    )
    assert result == {
        "model": "Qwen/Qwen3-Reranker-0.6B",
        "scores": [0.31, 0.92],
        "ranked_candidates": [
            {"rank": 1, "candidate": DEMO_CANDIDATES[1], "score": 0.92},
            {"rank": 2, "candidate": DEMO_CANDIDATES[0], "score": 0.31},
        ],
        "request": {
            "served_by": "remote",
            "usage": {"input_tokens": 12, "output_tokens": 4},
            "credits_debited": 1,
            "cost_usd": 0.0,
        },
    }


def test_score_demo_omits_absent_metadata() -> None:
    result = score_demo(
        FakeClient({"scores": [
            {"item_id": "candidate-1", "score": 0.5, "rank": 0},
            {"item_id": "candidate-2", "score": 0.2, "rank": 1},
        ]}),
        FakeItem,
        "model",
    )
    assert "request" not in result


@pytest.mark.parametrize(
    "scores",
    [
        [
            {"score": 0.8, "rank": 0},
            {"item_id": "candidate-2", "score": 0.2, "rank": 1},
        ],
        [
            {"item_id": "candidate-1", "score": 0.8, "rank": 0},
            {"item_id": "candidate-1", "score": 0.2, "rank": 1},
        ],
        [
            {"item_id": "unknown", "score": 0.8, "rank": 0},
            {"item_id": "candidate-2", "score": 0.2, "rank": 1},
        ],
    ],
    ids=["missing-id", "duplicate-id", "unexpected-id"],
)
def test_score_demo_rejects_incomplete_or_unexpected_item_ids(scores: list[dict[str, object]]) -> None:
    with pytest.raises(ValueError, match="item IDs"):
        score_demo(FakeClient({"scores": scores}), FakeItem, "model")


def test_score_demo_rejects_malformed_score_value() -> None:
    with pytest.raises(ValueError, match="malformed"):
        score_demo(
            FakeClient({"scores": [
                {"item_id": "candidate-1", "score": "bad", "rank": 0},
                {"item_id": "candidate-2", "score": 0.2, "rank": 1},
            ]}),
            FakeItem,
            "model",
        )


def test_safe_error_redacts_configured_api_key() -> None:
    secret = "sie_secret_test_value"
    message = safe_error(RuntimeError(f"network failed: {secret}"), secret)
    assert secret not in message
    assert "[REDACTED]" in message
