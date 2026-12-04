"""Prewarm the small models included in the configured local CPU bundle."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import yaml

from src.api.readiness import (
    DEFAULT_PREWARM_RECEIPT_PATH,
    PrewarmModel,
    clear_prewarm_receipt,
    configured_prewarm_models,
    load_prewarm_models,
    write_prewarm_receipt,
)


def models_to_prewarm(rules: dict[str, Any]) -> list[str]:
    """Resolve configured local prewarm roles to their pinned model IDs."""
    return [model.model_id for model in configured_prewarm_models(rules)]


def _read_api_health(api_healthz_url: str) -> dict[str, Any]:
    """Read the running API's startup ID and exact prewarm receipt view."""
    with urlopen(api_healthz_url, timeout=10) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise RuntimeError("API health endpoint returned an invalid response")
    startup_id = payload.get("startup_id")
    if not isinstance(startup_id, str) or not startup_id:
        raise RuntimeError("API health response omitted its startup ID")
    return payload


def main(
    base_url: str = "http://localhost:8080",
    timeout_s: int | None = None,
    rules_path: str = "rules.yaml",
    receipt_path: Path = DEFAULT_PREWARM_RECEIPT_PATH,
    api_healthz_url: str = "http://localhost:8000/healthz",
) -> None:
    try:
        from sie_sdk import SIEClient
    except ImportError as exc:
        raise RuntimeError("sie-sdk is required for prewarm (pip install sie-sdk)") from exc

    with open(rules_path, encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    if not isinstance(rules, dict):
        raise ValueError(f"invalid rules file: {rules_path}")
    prewarm_models = configured_prewarm_models(rules)
    models = [model.model_id for model in prewarm_models]
    configured_timeout = (rules.get("demo") or {}).get("provision_timeout_s")
    selected_timeout = timeout_s if timeout_s is not None else configured_timeout
    if not isinstance(selected_timeout, int) or selected_timeout <= 0:
        raise ValueError("rules.yaml demo.provision_timeout_s must be a positive integer")

    clear_prewarm_receipt(receipt_path)
    startup_id = _read_api_health(api_healthz_url)["startup_id"]
    started = time.monotonic()
    client = SIEClient(base_url)
    for model_id in models:
        client.wait_for_capacity("l4", model=model_id, timeout_s=selected_timeout)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    write_prewarm_receipt(
        receipt_path,
        startup_id=startup_id,
        models=prewarm_models,
        warm_ms=elapsed_ms,
    )
    try:
        final_health = _read_api_health(api_healthz_url)
        expected_models = [model.model_id for model in prewarm_models]
        if (
            final_health.get("startup_id") != startup_id
            or final_health.get("loaded") is not True
            or final_health.get("prewarm_models") != expected_models
        ):
            raise RuntimeError("API did not accept the current prewarm receipt")
    except Exception:
        clear_prewarm_receipt(receipt_path)
        raise
    for model_id in models:
        print(f"warm ok: {model_id}")
    print(f"warm_ms={elapsed_ms}")


if __name__ == "__main__":
    main()
