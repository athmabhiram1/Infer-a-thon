from __future__ import annotations

import json
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

import scripts.prewarm as prewarm
from scripts.prewarm import ROLE_KINDS, models_to_prewarm
from src.api.readiness import load_prewarm_models, read_prewarm_status

GATE_ROLES = ["embed", "rerank", "pii_ner", "guard_qwen", "narrate"]


def _rules_file(tmp_path: Path, roles: list[str]) -> Path:
    with open("rules.yaml", encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    rules["demo"]["prewarm_model_roles"] = roles
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(rules), encoding="utf-8")
    return path


def test_prewarm_models_are_selected_from_rules() -> None:
    with open("rules.yaml", encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)
    models = models_to_prewarm(rules)
    expected = [rules["models"][role] for role in rules["demo"]["prewarm_model_roles"]]
    assert models == expected
    assert models  # never an empty receipt


def test_every_gate_role_has_a_warm_call() -> None:
    for role in ("embed", "rerank", "pii_ner", "extract_ner", "guard_qwen", "narrate", "decide"):
        assert role in ROLE_KINDS


class FakeSIE:
    """Records the SDK call used per model; mirrors real sync-client kwargs."""

    instances: list["FakeSIE"] = []

    def __init__(self, *args, **kwargs) -> None:
        assert args == () and kwargs == {}
        self.calls: list[tuple[str, str, dict]] = []
        FakeSIE.instances.append(self)

    def _record(self, kind: str, model: str, kwargs: dict) -> dict:
        assert kwargs["wait_for_capacity"] is True
        assert kwargs["provision_timeout_s"] == 900.0
        self.calls.append((kind, model, kwargs))
        return {"request": {"served_by": "serverless"}}

    def encode(self, model, item, **kw):
        return self._record("encode", model, kw)

    def score(self, model, query, items, **kw):
        assert items[0]["id"] == "item-0" if isinstance(items[0], dict) else True
        return self._record("score", model, kw)

    def extract(self, model, item, *, labels, **kw):
        assert labels
        return self._record("extract", model, kw)

    def chat_completions(self, model, messages, **kw):
        assert [m["role"] for m in messages] == ["user"]
        return self._record("chat", model, kw)

    def wait_for_capacity(self, *a, **k):  # must never be used for warming
        raise AssertionError("wait_for_capacity(gpu, ...) must not be used")


def test_prewarm_warms_each_gate_model_with_its_real_call_and_publishes_receipt(
    monkeypatch, tmp_path
) -> None:
    FakeSIE.instances.clear()
    fake_sdk = ModuleType("sie_sdk")
    fake_sdk.SIEClient = FakeSIE
    monkeypatch.setitem(sys.modules, "sie_sdk", fake_sdk)
    rules_path = _rules_file(tmp_path, GATE_ROLES)
    receipt_path = tmp_path / "prewarm.json"
    startup_id = "api-process-1"
    health_calls = 0

    def api_health(_url: str) -> dict:
        nonlocal health_calls
        health_calls += 1
        if health_calls == 1:
            return {"status": "ok", "startup_id": startup_id, "loaded": False}
        accepted = read_prewarm_status(
            receipt_path, startup_id=startup_id,
            expected_models=load_prewarm_models(rules_path),
        )
        return {"status": "ok", "startup_id": startup_id, "loaded": accepted.loaded,
                "prewarm_models": [m.model_id for m in accepted.models]}

    monkeypatch.setattr(prewarm, "_read_api_health", api_health)
    detail_path = tmp_path / "detail.json"
    prewarm.main(rules_path=str(rules_path), receipt_path=receipt_path, detail_path=detail_path)

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["startup_id"] == startup_id
    assert [m["role"] for m in receipt["models"]] == GATE_ROLES
    assert health_calls == 2
    calls = {model: kind for kind, model, _ in FakeSIE.instances[0].calls}
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8"))["models"]
    assert calls == {
        rules["embed"]: "encode",
        rules["rerank"]: "score",
        rules["pii_ner"]: "extract",
        rules["guard_qwen"]: "chat",
        rules["narrate"]: "chat",
    }
    detail = json.loads(detail_path.read_text(encoding="utf-8"))
    assert all(isinstance(m["warm_ms"], int) for m in detail["models"])
    assert "api_key" not in json.dumps(detail).lower()


def test_failed_warm_leaves_no_readiness_receipt(monkeypatch, tmp_path) -> None:
    class FailingSIE(FakeSIE):
        def score(self, *a, **k):
            raise RuntimeError("capacity unavailable")

    fake_sdk = ModuleType("sie_sdk")
    fake_sdk.SIEClient = FailingSIE
    monkeypatch.setitem(sys.modules, "sie_sdk", fake_sdk)
    rules_path = _rules_file(tmp_path, ["embed", "rerank"])
    receipt_path = tmp_path / "prewarm.json"
    receipt_path.write_text("stale", encoding="utf-8")
    monkeypatch.setattr(
        prewarm, "_read_api_health",
        lambda _url: {"status": "ok", "startup_id": "api-process-1"},
    )
    with pytest.raises(RuntimeError, match="capacity unavailable"):
        prewarm.main(rules_path=str(rules_path), receipt_path=receipt_path, detail_path=None)
    assert not receipt_path.exists()