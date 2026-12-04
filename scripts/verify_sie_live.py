"""Run one real SIE encode smoke call without printing credentials."""
from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol


ROOT = Path(__file__).resolve().parent.parent
PROMPT = "Hello from BatonGate"


class EncodeClient(Protocol):
    def encode(self, model: str, item: object) -> object: ...


class ItemFactory(Protocol):
    def __call__(self, *, text: str) -> object: ...


def load_dotenv(path: Path) -> None:
    """Load missing environment keys from a local dotenv file."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())


def encode_smoke(
    client: EncodeClient,
    item_factory: ItemFactory,
    model_id: str,
) -> int:
    """Call encode with an SDK Item and return the response vector width."""
    result = client.encode(model_id, item_factory(text=PROMPT))
    dimensions = _vector_dimensions(result)
    if dimensions is None or dimensions <= 0:
        raise ValueError("SIE encode response contains no dense vector")
    return dimensions


def safe_error(error: Exception, secret: str) -> str:
    """Format an error while removing the configured API key if echoed."""
    detail = str(error)
    if secret:
        detail = detail.replace(secret, "[REDACTED]")
    return f"{type(error).__name__}: {detail}"


def _vector_dimensions(result: object) -> int | None:
    if isinstance(result, Mapping):
        vector = result.get("dense", result.get("embedding"))
        if vector is None and "dims" in result:
            vector = result
        return _dimensions_from_vector(vector)
    return _dimensions_from_vector(getattr(result, "dense", None))


def _dimensions_from_vector(vector: object) -> int | None:
    if isinstance(vector, Mapping):
        declared_dimensions = vector.get("dims")
        if isinstance(declared_dimensions, int) and declared_dimensions > 0:
            return declared_dimensions
        for key in ("vector", "values", "embedding"):
            nested = vector.get(key)
            if nested is not None:
                return _dimensions_from_vector(nested)
        return None

    shape = getattr(vector, "shape", None)
    if isinstance(shape, tuple) and shape:
        return int(shape[-1])
    if isinstance(vector, Sequence) and not isinstance(vector, (str, bytes)):
        if not vector:
            return None
        first = vector[0]
        if isinstance(first, Sequence) and not isinstance(first, (str, bytes)):
            return len(first) or None
        return len(vector)
    return None


def _configured_embed_model() -> str:
    try:
        repository_root = str(ROOT)
        if repository_root not in sys.path:
            sys.path.insert(0, repository_root)

        import yaml

        from src.gate.model_registry import assert_allowed

        rules = yaml.safe_load((ROOT / "rules.yaml").read_text(encoding="utf-8"))
        model_id = (rules or {}).get("models", {}).get("embed")
        if not isinstance(model_id, str) or not model_id:
            raise ValueError("rules.yaml is missing models.embed")
        assert_allowed(model_id)
        return model_id
    except Exception as exc:
        raise RuntimeError(f"could not load the pinned embed model: {exc}") from exc


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("SIE_API_KEY", "")
    if not key or "PASTE" in key:
        print("FAIL: SIE_API_KEY missing or still placeholder; set it in .env (never commit it).")
        return 1
    try:
        from sie_sdk import SIEClient  # type: ignore[import-not-found]
        from sie_sdk.types import Item  # type: ignore[import-not-found]
    except ImportError:
        print("FAIL: sie-sdk is unavailable in this Python environment.")
        return 1

    try:
        model_id = _configured_embed_model()
        client = SIEClient()
        dimensions = encode_smoke(client, Item, model_id)
    except Exception as exc:
        print(f"FAIL: SIE encode call failed: {safe_error(exc, key)}")
        print("If the model is provisioning, wait for capacity and retry; verify the key region if denied.")
        return 1

    print(f"encode OK: model={model_id}, dimensions={dimensions}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
