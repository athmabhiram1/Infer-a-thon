from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import src.api.main as api


from src.api.readiness import load_prewarm_models

# Derived from rules.yaml demo.prewarm_model_roles so fixtures track the config.
PREWARM = load_prewarm_models(Path("rules.yaml"))
PREWARM_ROLES = [m.role for m in PREWARM]
PREWARM_MODELS = [m.model_id for m in PREWARM]


def _write_receipt(path: Path, startup_id: str, models: list[str]) -> None:
    path.write_text(
        json.dumps({
            "schema": "batongate/prewarm-v1",
            "startup_id": startup_id,
            "models": [
                {"role": role, "model_id": model_id}
                for role, model_id in zip(PREWARM_ROLES, models)
            ],
            "warm_ms": 10,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }),
        encoding="utf-8",
    )


def _fake_build_verdict(inference_calls: list[str]):
    def build(*_args, **_kwargs) -> dict:
        inference_calls.append("gate")
        return {
            "verdict": "GREEN",
            "route_source": "test",
            "why": [],
            "tests_to_run": [],
            "owner_to_tag": "",
            "evidence_id": "ev_test",
            "served_by": None,
            "cost_usd": None,
            "metering": None,
            "latency_ms": 1,
        }

    return build


def test_gate_fails_closed_before_prewarmer_receipt_without_calling_inference(
    monkeypatch, tmp_path: Path
) -> None:
    ledger_entries: list[dict] = []
    inference_calls: list[str] = []

    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", tmp_path / "prewarm.json", raising=False)
    monkeypatch.setattr(api, "_MODEL_PROBES", {"Qwen/Qwen3Guard-Gen-4B": {"loaded_at": 1}})

    monkeypatch.setattr(api, "build_verdict", _fake_build_verdict(inference_calls))
    monkeypatch.setattr(api, "_append_ledger", ledger_entries.append)

    response = TestClient(api.app).post("/gate", json={"diff": "def add(a, b): return a + b"})

    assert response.status_code == 503
    assert response.json()["verdict"] == "RED"
    assert any("prewarm" in reason.lower() for reason in response.json()["why"])
    assert inference_calls == []
    assert len(ledger_entries) == 1
    assert ledger_entries[0]["verdict"] == "RED"


def test_stale_startup_receipt_does_not_open_gate(monkeypatch, tmp_path: Path) -> None:
    receipt_path = tmp_path / "prewarm.json"
    _write_receipt(receipt_path, startup_id="old-process", models=PREWARM_MODELS)
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt_path, raising=False)
    monkeypatch.setattr(api, "_API_STARTUP_ID", "current-process", raising=False)
    monkeypatch.setattr(api, "_MODEL_PROBES", {})
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)

    inference_calls: list[str] = []
    monkeypatch.setattr(api, "build_verdict", _fake_build_verdict(inference_calls))

    response = TestClient(api.app).post("/gate", json={"diff": "def add(a, b): return a + b"})

    assert response.status_code == 503
    assert response.json()["verdict"] == "RED"
    assert inference_calls == []


def test_matching_receipt_reports_only_configured_prewarm_models_as_loaded(
    monkeypatch, tmp_path: Path
) -> None:
    receipt_path = tmp_path / "prewarm.json"
    startup_id = "current-process"
    _write_receipt(receipt_path, startup_id=startup_id, models=PREWARM_MODELS)
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt_path, raising=False)
    monkeypatch.setattr(api, "_API_STARTUP_ID", startup_id, raising=False)
    monkeypatch.setattr(api, "_MODEL_PROBES", {})

    health = TestClient(api.app).get("/healthz").json()

    assert health["loaded"] is True
    assert health["startup_id"] == startup_id
    assert health["prewarm_models"] == PREWARM_MODELS
    # Only configured roles are reported; guard is now a configured role (lane B),
    # while an unconfigured catalog model must never appear as loaded.
    assert "Qwen/Qwen3Guard-Gen-4B" in health["prewarm_models"]
    assert "Qwen/Qwen3-Reranker-0.6B" not in health["prewarm_models"]


def test_matching_receipt_allows_gate_to_reach_inference(monkeypatch, tmp_path: Path) -> None:
    receipt_path = tmp_path / "prewarm.json"
    startup_id = "current-process"
    _write_receipt(receipt_path, startup_id=startup_id, models=PREWARM_MODELS)
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt_path, raising=False)
    monkeypatch.setattr(api, "_API_STARTUP_ID", startup_id, raising=False)
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)
    inference_calls: list[str] = []
    monkeypatch.setattr(api, "build_verdict", _fake_build_verdict(inference_calls))

    response = TestClient(api.app).post("/gate", json={"diff": "def add(a, b): return a + b"})

    assert response.status_code == 200
    assert inference_calls == ["gate"]
