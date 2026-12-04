from __future__ import annotations

import json
import sys
from types import ModuleType

import yaml

import scripts.prewarm as prewarm
from scripts.prewarm import models_to_prewarm
from src.api.readiness import load_prewarm_models, read_prewarm_status


def test_prewarm_models_are_selected_from_rules_and_local_cpu_roles() -> None:
    with open("rules.yaml", encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)

    models = models_to_prewarm(rules)

    assert models == [rules["models"]["embed"], rules["models"]["rerank_cheap_alt"]]
    assert all("Guard" not in model and "27B" not in model for model in models)


def test_prewarm_publishes_receipt_only_after_all_capacity_waits(monkeypatch, tmp_path) -> None:
    class FakeClient:
        def __init__(self, _base_url: str) -> None:
            self.waited: list[str] = []

        def wait_for_capacity(self, _pool: str, *, model: str, timeout_s: int) -> None:
            assert timeout_s == 900
            self.waited.append(model)

    client_instances: list[FakeClient] = []

    def make_client(base_url: str) -> FakeClient:
        client = FakeClient(base_url)
        client_instances.append(client)
        return client

    fake_sdk = ModuleType("sie_sdk")
    fake_sdk.SIEClient = make_client
    monkeypatch.setitem(sys.modules, "sie_sdk", fake_sdk)

    receipt_path = tmp_path / "prewarm.json"
    startup_id = "api-process-1"
    health_calls = 0

    def api_health(_url: str) -> dict:
        nonlocal health_calls
        health_calls += 1
        if health_calls == 1:
            return {"status": "ok", "startup_id": startup_id, "loaded": False}
        accepted = read_prewarm_status(
            receipt_path,
            startup_id=startup_id,
            expected_models=load_prewarm_models(),
        )
        return {
            "status": "ok",
            "startup_id": startup_id,
            "loaded": accepted.loaded,
            "prewarm_models": [model.model_id for model in accepted.models],
        }

    monkeypatch.setattr(prewarm, "_read_api_health", api_health)
    prewarm.main(receipt_path=receipt_path)

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["startup_id"] == startup_id
    assert client_instances[0].waited == [
        model.model_id for model in load_prewarm_models()
    ]
    assert health_calls == 2


def test_failed_capacity_wait_leaves_no_readiness_receipt(monkeypatch, tmp_path) -> None:
    class FailingClient:
        def __init__(self, _base_url: str) -> None:
            pass

        def wait_for_capacity(self, *_args, **_kwargs) -> None:
            raise RuntimeError("capacity unavailable")

    fake_sdk = ModuleType("sie_sdk")
    fake_sdk.SIEClient = FailingClient
    monkeypatch.setitem(sys.modules, "sie_sdk", fake_sdk)
    receipt_path = tmp_path / "prewarm.json"
    receipt_path.write_text("stale", encoding="utf-8")
    monkeypatch.setattr(
        prewarm,
        "_read_api_health",
        lambda _url: {"status": "ok", "startup_id": "api-process-1"},
    )

    import pytest

    with pytest.raises(RuntimeError, match="capacity unavailable"):
        prewarm.main(receipt_path=receipt_path)
    assert not receipt_path.exists()
