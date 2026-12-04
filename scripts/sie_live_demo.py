"""Run one live SIE reranker score call and print sanitized JSON."""
from __future__ import annotations

import json
import math
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol


ROOT = Path(__file__).resolve().parent.parent
DEMO_QUERY = "Which change adds a check that rejects an empty bearer token?"
DEMO_CANDIDATES = (
    "Add a validation check that rejects an empty bearer token before authentication.",
    "Update the changelog formatting for the next release.",
)
DEMO_CANDIDATE_IDS = ("candidate-1", "candidate-2")
REQUEST_FIELDS = (
    "id", "served_by", "upstream", "fallback_reason", "credits_debited",
    "usage",
)


class ScoreClient(Protocol):
    def score(self, model: str, query: object, items: list[object]) -> object: ...


class ItemFactory(Protocol):
    def __call__(self, *, text: str, id: str | None = None) -> object: ...


def load_dotenv(path: Path) -> None:
    """Load missing environment keys from a local dotenv file."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())


def _value(container: object, name: str) -> object:
    if isinstance(container, Mapping):
        return container.get(name)
    return getattr(container, name, None)


def _scores_by_item_id(result: object) -> dict[str, float]:
    scores = _value(result, "scores")
    if not isinstance(scores, Sequence) or isinstance(scores, (str, bytes)):
        raise ValueError("malformed SIE score response: scores must be a sequence")
    parsed: dict[str, float] = {}
    for entry in scores:
        item_id = _value(entry, "item_id")
        if not isinstance(item_id, str) or not item_id:
            raise ValueError("malformed SIE score response: score entry is missing item IDs")
        if item_id in parsed:
            raise ValueError("malformed SIE score response: duplicate item IDs")
        value = _value(entry, "score")
        if isinstance(value, bool):
            raise ValueError("malformed SIE score response: score is not numeric")
        try:
            score = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("malformed SIE score response: score is not numeric") from exc
        if not math.isfinite(score):
            raise ValueError("malformed SIE score response: score is not finite")
        parsed[item_id] = score
    expected_ids = set(DEMO_CANDIDATE_IDS)
    received_ids = set(parsed)
    if received_ids != expected_ids:
        raise ValueError("malformed SIE score response: unexpected or missing item IDs")
    return parsed


def _request_metadata(result: object) -> dict[str, object]:
    request = _value(result, "request")
    if request is None:
        return {}
    return {
        field: _value(request, field)
        for field in REQUEST_FIELDS
        if _value(request, field) is not None
    }


def score_demo(client: ScoreClient, item_factory: ItemFactory, model_id: str) -> dict[str, object]:
    """Score two fixed candidates and retain only returned safe metadata."""
    result = client.score(
        model_id,
        item_factory(text=DEMO_QUERY),
        [
            item_factory(text=text, id=item_id)
            for text, item_id in zip(DEMO_CANDIDATES, DEMO_CANDIDATE_IDS)
        ],
    )
    scores_by_id = _scores_by_item_id(result)
    scores = [scores_by_id[item_id] for item_id in DEMO_CANDIDATE_IDS]
    ranked = sorted(
        zip(DEMO_CANDIDATE_IDS, DEMO_CANDIDATES),
        key=lambda pair: scores_by_id[pair[0]],
        reverse=True,
    )
    output: dict[str, object] = {
        "model": model_id,
        "scores": scores,
        "ranked_candidates": [
            {"rank": rank, "candidate": text, "score": scores_by_id[item_id]}
            for rank, (item_id, text) in enumerate(ranked, start=1)
        ],
    }
    metadata = _request_metadata(result)
    if metadata:
        output["request"] = metadata
    return output


def _configured_model() -> str:
    import yaml

    rules = yaml.safe_load((ROOT / "rules.yaml").read_text(encoding="utf-8"))
    model_id = (rules or {}).get("models", {}).get("rerank_cheap_alt")
    if not isinstance(model_id, str) or not model_id:
        raise ValueError("rules.yaml is missing models.rerank_cheap_alt")
    repository_root = str(ROOT)
    if repository_root not in sys.path:
        sys.path.insert(0, repository_root)
    from src.gate.model_registry import assert_allowed

    assert_allowed(model_id)
    return model_id


def safe_error(error: Exception, secret: str) -> str:
    """Format an error without exposing the configured API key."""
    detail = str(error)
    if secret:
        detail = detail.replace(secret, "[REDACTED]")
    return f"{type(error).__name__}: {detail}"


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
        payload = score_demo(SIEClient(), Item, _configured_model())
    except Exception as exc:
        print(f"FAIL: SIE score call failed: {safe_error(exc, key)}")
        return 1
    print(json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
