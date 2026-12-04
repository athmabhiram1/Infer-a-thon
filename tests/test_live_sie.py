from __future__ import annotations

from dataclasses import dataclass

import pytest

from scripts.verify_sie_live import encode_smoke, safe_error


@dataclass(frozen=True)
class FakeItem:
    text: str


class FakeSIEClient:
    def __init__(self, result: object) -> None:
        self.result = result
        self.call: tuple[str, FakeItem] | None = None

    def encode(self, model: str, item: FakeItem) -> object:
        self.call = (model, item)
        return self.result


def test_live_encode_uses_pinned_model_and_item_object() -> None:
    client = FakeSIEClient({"dense": [[0.1, 0.2, 0.3]]})
    dimensions = encode_smoke(client, FakeItem, "BAAI/bge-m3")
    assert dimensions == 3
    assert client.call == (
        "BAAI/bge-m3",
        FakeItem(text="Hello from BatonGate"),
    )


def test_live_encode_rejects_missing_vector_instead_of_guessing() -> None:
    with pytest.raises(ValueError, match="no dense vector"):
        encode_smoke(FakeSIEClient({"request": {"served_by": "relay"}}), FakeItem, "BAAI/bge-m3")


def test_error_formatter_redacts_the_api_key() -> None:
    secret = "sie_secret_for_test_only"
    formatted = safe_error(RuntimeError(f"request failed with {secret}"), secret)
    assert secret not in formatted
    assert "[REDACTED]" in formatted
