"""Prewarm the small models included in the configured local CPU bundle."""
from __future__ import annotations

import time
from typing import Any

import yaml

from src.gate.model_registry import assert_allowed


def models_to_prewarm(rules: dict[str, Any]) -> list[str]:
    """Resolve configured local prewarm roles to their pinned model IDs."""
    models = rules.get("models")
    roles = (rules.get("demo") or {}).get("prewarm_model_roles")
    if not isinstance(models, dict) or not isinstance(roles, list) or not roles:
        raise ValueError("rules.yaml must define models and demo.prewarm_model_roles")

    resolved: list[str] = []
    for role in roles:
        model_id = models.get(role) if isinstance(role, str) else None
        if not isinstance(model_id, str) or not model_id:
            raise ValueError(f"rules.yaml has no model ID for prewarm role {role!r}")
        assert_allowed(model_id)
        resolved.append(model_id)
    return resolved


def main(
    base_url: str = "http://localhost:8080",
    timeout_s: int | None = None,
    rules_path: str = "rules.yaml",
) -> None:
    try:
        from sie_sdk import SIEClient
    except ImportError as exc:
        raise RuntimeError("sie-sdk is required for prewarm (pip install sie-sdk)") from exc

    with open(rules_path, encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    if not isinstance(rules, dict):
        raise ValueError(f"invalid rules file: {rules_path}")
    models = models_to_prewarm(rules)
    configured_timeout = (rules.get("demo") or {}).get("provision_timeout_s")
    selected_timeout = timeout_s if timeout_s is not None else configured_timeout
    if not isinstance(selected_timeout, int) or selected_timeout <= 0:
        raise ValueError("rules.yaml demo.provision_timeout_s must be a positive integer")

    started = time.monotonic()
    client = SIEClient(base_url)
    for model_id in models:
        client.wait_for_capacity("l4", model=model_id, timeout_s=selected_timeout)
        print(f"warm ok: {model_id}")
    elapsed_ms = int((time.monotonic() - started) * 1000)
    print(f"warm_ms={elapsed_ms}")


if __name__ == "__main__":
    main()
