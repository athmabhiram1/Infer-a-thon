"""Cross-process prewarm receipts for the API readiness gate."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

from src.gate.model_registry import assert_allowed


PREWARM_RECEIPT_SCHEMA = "batongate/prewarm-v1"
DEFAULT_PREWARM_RECEIPT_PATH = Path("logs/prewarm.json")


@dataclass(frozen=True)
class PrewarmModel:
    role: str
    model_id: str


@dataclass(frozen=True)
class PrewarmStatus:
    loaded: bool
    models: tuple[PrewarmModel, ...] = ()
    warm_ms: int | None = None
    created_at: str | None = None


def configured_prewarm_models(rules: Mapping[str, Any]) -> tuple[PrewarmModel, ...]:
    """Resolve the exact roles configured for local prewarm from rules.yaml."""
    models = rules.get("models")
    prewarm_roles = (rules.get("demo") or {}).get("prewarm_model_roles")
    if not isinstance(models, Mapping) or not isinstance(prewarm_roles, list) or not prewarm_roles:
        raise ValueError("rules.yaml must define models and demo.prewarm_model_roles")

    resolved: list[PrewarmModel] = []
    seen_roles: set[str] = set()
    for role in prewarm_roles:
        if not isinstance(role, str) or not role or role in seen_roles:
            raise ValueError("prewarm roles must be unique non-empty strings")
        model_id = models.get(role)
        if not isinstance(model_id, str) or not model_id:
            raise ValueError(f"rules.yaml has no model ID for prewarm role {role!r}")
        assert_allowed(model_id)
        seen_roles.add(role)
        resolved.append(PrewarmModel(role=role, model_id=model_id))
    return tuple(resolved)


def load_prewarm_models(rules_path: Path = Path("rules.yaml")) -> tuple[PrewarmModel, ...]:
    """Load and validate the configured prewarm roles from rules.yaml."""
    import yaml

    with rules_path.open(encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    if not isinstance(rules, Mapping):
        raise ValueError(f"invalid rules file: {rules_path}")
    return configured_prewarm_models(rules)


def clear_prewarm_receipt(path: Path) -> None:
    """Remove a prior receipt before beginning a new prewarm attempt."""
    path.unlink(missing_ok=True)


def write_prewarm_receipt(
    path: Path,
    *,
    startup_id: str,
    models: Sequence[PrewarmModel],
    warm_ms: int,
) -> None:
    """Atomically publish only a fully successful, startup-bound prewarm."""
    if (
        not startup_id
        or not models
        or not isinstance(warm_ms, int)
        or isinstance(warm_ms, bool)
        or warm_ms < 0
    ):
        raise ValueError("prewarm receipt requires startup ID, models, and non-negative duration")
    payload = {
        "schema": PREWARM_RECEIPT_SCHEMA,
        "startup_id": startup_id,
        "models": [{"role": model.role, "model_id": model.model_id} for model in models],
        "warm_ms": warm_ms,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(payload, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def read_prewarm_status(
    path: Path,
    *,
    startup_id: str,
    expected_models: Sequence[PrewarmModel],
) -> PrewarmStatus:
    """Accept only a complete receipt for this process and configured roles."""
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            return PrewarmStatus(loaded=False)
        if payload.get("schema") != PREWARM_RECEIPT_SCHEMA:
            return PrewarmStatus(loaded=False)
        if payload.get("startup_id") != startup_id:
            return PrewarmStatus(loaded=False)

        raw_models = payload.get("models")
        if not isinstance(raw_models, list) or not raw_models:
            return PrewarmStatus(loaded=False)
        models = tuple(
            PrewarmModel(role=row["role"], model_id=row["model_id"])
            for row in raw_models
            if isinstance(row, dict)
            and isinstance(row.get("role"), str)
            and isinstance(row.get("model_id"), str)
        )
        if len(models) != len(raw_models):
            return PrewarmStatus(loaded=False)
        if models != tuple(expected_models):
            return PrewarmStatus(loaded=False)

        warm_ms = payload.get("warm_ms")
        if not isinstance(warm_ms, int) or isinstance(warm_ms, bool) or warm_ms < 0:
            return PrewarmStatus(loaded=False)
        created_at = payload.get("created_at")
        if not isinstance(created_at, str):
            return PrewarmStatus(loaded=False)
        created_timestamp = datetime.fromisoformat(created_at)
        if created_timestamp.tzinfo is None:
            return PrewarmStatus(loaded=False)
        return PrewarmStatus(
            loaded=True,
            models=models,
            warm_ms=warm_ms,
            created_at=created_at,
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return PrewarmStatus(loaded=False)
