"""Prewarm every SIE model the /gate path calls and publish the readiness receipt.

Each configured role (``rules.yaml`` ``demo.prewarm_model_roles``) is warmed with
one tiny REAL call of the kind /gate uses (encode / score / extract /
chat_completions / decisions), using the SDK's ``wait_for_capacity=True`` +
``provision_timeout_s`` retry so a cold 503 PROVISIONING is waited out. The
SDK's ``client.wait_for_capacity(gpu, model=...)`` is NOT used: it needs a GPU
type and can only warm encoders.

Credentials come from the environment (``SIE_API_KEY``); a local ``.env`` is
loaded for missing keys only. Nothing secret is printed or written.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.api.readiness import (  # noqa: E402
    DEFAULT_PREWARM_RECEIPT_PATH,
    PrewarmModel,
    clear_prewarm_receipt,
    configured_prewarm_models,
    load_prewarm_models,
    write_prewarm_receipt,
)

DETAIL_PATH = Path("logs/prewarm_detail.json")
MAX_PARALLEL_WARMS = 4

# role -> how /gate (or its advisory lanes) calls that model.
ROLE_KINDS = {
    "embed": "encode",
    "rerank": "score",
    "rerank_cheap_alt": "score",
    "extract_ner": "extract",
    "pii_ner": "extract",
    "classify": "extract",
    "guard_qwen": "guard",
    "guard_granite": "guard",
    "narrate": "chat",
    "remediate": "chat",
    "decide": "decide",
}


def load_dotenv(path: Path) -> None:
    """Load missing environment keys from a local dotenv file (never printed)."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def models_to_prewarm(rules: dict[str, Any]) -> list[str]:
    """Resolve configured prewarm roles to their pinned model IDs."""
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


def _warm_one(client: Any, model: PrewarmModel, timeout_s: int, rules: dict) -> dict:
    """Warm one role; return its honest timing + sanitized request metadata."""
    kind = ROLE_KINDS.get(model.role)
    if kind is None:
        raise ValueError(f"no warm call is defined for prewarm role {model.role!r}")
    started = time.monotonic()
    if kind == "decide":
        from src.gate.decide import decide_merge_ready

        result = decide_merge_ready(
            {"verdict": "allow", "route": "main"}, rules=rules, timeout_s=float(timeout_s))
        if not result.get("served"):
            raise RuntimeError(f"decide warm failed: {result.get('error')}")
        request = result.get("metering")
    else:
        from src.gate.sie_client import warm_model

        request = warm_model(client, kind, model.model_id, timeout_s=timeout_s)["request"]
    return {
        "role": model.role,
        "model_id": model.model_id,
        "kind": kind,
        "warm_ms": int((time.monotonic() - started) * 1000),
        "request": request,
    }


def _make_client(base_url: str | None) -> Any:
    from sie_sdk import SIEClient

    # base_url None -> SDK resolves SIE_BASE_URL, else Serverless when
    # SIE_API_KEY is set (the key is read by the SDK, never by this script).
    return SIEClient(base_url) if base_url else SIEClient()


def main(
    base_url: str | None = None,
    timeout_s: int | None = None,
    rules_path: str = "rules.yaml",
    receipt_path: Path = DEFAULT_PREWARM_RECEIPT_PATH,
    api_healthz_url: str = os.environ.get("BATONGATE_HEALTHZ_URL", "http://localhost:8000/healthz"),
    detail_path: Path | None = DETAIL_PATH,
) -> None:
    try:
        import sie_sdk  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("sie-sdk is required for prewarm (pip install sie-sdk)") from exc

    with open(rules_path, encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    if not isinstance(rules, dict):
        raise ValueError(f"invalid rules file: {rules_path}")
    prewarm_models = configured_prewarm_models(rules)
    configured_timeout = (rules.get("demo") or {}).get("provision_timeout_s")
    selected_timeout = timeout_s if timeout_s is not None else configured_timeout
    if not isinstance(selected_timeout, int) or selected_timeout <= 0:
        raise ValueError("rules.yaml demo.provision_timeout_s must be a positive integer")

    clear_prewarm_receipt(receipt_path)
    startup_id = _read_api_health(api_healthz_url)["startup_id"]
    client = _make_client(base_url)

    # One warm per distinct model ID; roles sharing a model reuse that result.
    unique: dict[str, PrewarmModel] = {}
    for model in prewarm_models:
        unique.setdefault(model.model_id, model)
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_WARMS, len(unique))) as pool:
        futures = {
            model_id: pool.submit(_warm_one, client, model, selected_timeout, rules)
            for model_id, model in unique.items()
        }
        details = {model_id: future.result() for model_id, future in futures.items()}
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
    if detail_path is not None:
        detail_path.parent.mkdir(parents=True, exist_ok=True)
        detail_path.write_text(
            json.dumps({"warm_ms": elapsed_ms, "models": list(details.values())},
                       indent=2, sort_keys=True, default=str),
            encoding="utf-8",
        )
    for detail in details.values():
        print(f"warm ok: {detail['model_id']} ({detail['kind']}, {detail['warm_ms']} ms)")
    print(f"warm_ms={elapsed_ms}")


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    main()
