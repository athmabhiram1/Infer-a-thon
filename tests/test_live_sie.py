from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from scripts.verify_sie_live import encode_smoke, safe_error


def test_model_loader_works_when_script_is_loaded_outside_repository(
    tmp_path: Path,
) -> None:
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "verify_sie_live.py"
    loader = (
        "import importlib.util, sys; "
        "spec = importlib.util.spec_from_file_location('verify_sie_live', sys.argv[1]); "
        "module = importlib.util.module_from_spec(spec); "
        "spec.loader.exec_module(module); "
        "print(module._configured_embed_model())"
    )
    result = subprocess.run(
        [sys.executable, "-c", loader, str(script_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "BAAI/bge-m3"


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
