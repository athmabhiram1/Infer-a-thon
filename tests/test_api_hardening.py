from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from pathlib import Path

import src.api.main as api
from src.api.readiness import PrewarmModel, write_prewarm_receipt


@pytest.fixture(autouse=True)
def current_startup_prewarm_receipt(monkeypatch, tmp_path: Path) -> None:
    # Hermetic: production leak/narrate/decide would call live SIE.
    monkeypatch.setattr(api, "sie_leak", lambda _text: {"verdict": "clean", "metering": []})
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    receipt_path = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt_path)
    write_prewarm_receipt(
        receipt_path,
        startup_id=api._API_STARTUP_ID,
        models=tuple(api._PREWARM_MODELS),
        warm_ms=1,
    )


class CounterSpy:
    def labels(self, *_labels: str) -> "CounterSpy":
        return self

    def inc(self) -> None:
        return None


class HistogramSpy:
    def __init__(self) -> None:
        self.values: list[float] = []

    def observe(self, value: float) -> None:
        self.values.append(value)


def test_secret_is_blocked_before_any_sie_request(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(api, "sie_guard", lambda text: calls.append(text) or {"label": "safe"})
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)

    response = TestClient(api.app).post(
        "/gate", json={"diff": "deployment token AKIAIOSFODNN7EXAMPLE"}
    )

    assert response.status_code == 200
    assert response.json()["verdict"] == "RED"
    assert response.headers["x-batongate-route"] == "deterministic-veto"
    assert calls == []


def test_ledger_failure_returns_red_503_before_gate_response(monkeypatch) -> None:
    def fail_append(_entry: dict) -> None:
        raise OSError("ledger unavailable")

    monkeypatch.setattr(api, "sie_guard", lambda _text: {"label": "safe"})
    monkeypatch.setattr(api, "_append_ledger", fail_append)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)
    api.clear_recent()

    diff = "def add(a, b): return a + b"
    permissive_evidence_id = api.make_evidence_id(diff, "GREEN")

    response = TestClient(api.app, raise_server_exceptions=False).post(
        "/gate", json={"diff": diff}
    )

    assert response.status_code == 503
    assert response.json()["verdict"] == "RED"
    assert response.json()["evidence_id"] == api.make_evidence_id(diff, "RED")
    assert response.json()["evidence_id"] != permissive_evidence_id
    assert any("evidence" in reason.lower() and "write" in reason.lower()
               for reason in response.json()["why"])
    assert all(row["id"] != permissive_evidence_id for row in api.get_recent())


def test_oversized_metering_still_applies_complete_budget_veto(monkeypatch) -> None:
    from src.gate.metering import MAX_METERING_CALLS

    monkeypatch.setattr(api, "sie_guard", lambda _text: {
        "label": "safe",
        "metering": [
            {"served_by": "dedicated", "cost_usd": 0.01}
            for _ in range(MAX_METERING_CALLS + 1)
        ],
    })
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)

    response = TestClient(api.app).post(
        "/gate", json={"diff": "def add(a, b): return a + b", "budget_cents": 20}
    )

    assert response.status_code == 200
    assert response.json()["verdict"] == "RED"
    assert response.json()["cost_usd"] == pytest.approx(0.21)
    assert "budget veto: cum_cost over budget" in response.json()["why"]
    assert response.json()["metering"] is None


def test_secret_veto_skips_router_rerank_call(monkeypatch) -> None:
    import src.gate.router as router

    calls: list[str] = []

    def record_route(query, *_args, **_kwargs):
        calls.append(query)
        return type("Plan", (), {"route": "allow", "top_intent": "handle", "margin": 1.0})()

    monkeypatch.setattr(router, "route_query", record_route)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)

    result = api.build_verdict(
        'AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"\n'
        "def handle():\n    return parse()\n\n"
        "def parse():\n    return 1\n",
        remediate_fn=None,
    )

    assert result["verdict"] == "RED"
    assert calls == []


def test_unknown_cost_is_not_recorded_as_zero_or_passed_to_histogram(monkeypatch) -> None:
    cost_histogram = HistogramSpy()
    monkeypatch.setattr(api, "sie_guard", lambda _text: {
        "label": "safe", "raw": {"request": {"served_by": "dedicated"}}
    })
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)
    monkeypatch.setattr(api, "_METRICS", True)
    monkeypatch.setattr(api, "_ROUTES", CounterSpy(), raising=False)
    monkeypatch.setattr(api, "_LAT", HistogramSpy(), raising=False)
    monkeypatch.setattr(api, "_COST", cost_histogram, raising=False)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)

    response = TestClient(api.app).post("/gate", json={"diff": "def add(a, b): return a + b"})

    assert response.status_code == 200
    assert response.json()["cost_usd"] is None
    assert cost_histogram.values == []


def test_repo_url_only_is_not_silently_treated_as_empty_diff(monkeypatch) -> None:
    monkeypatch.setattr(api, "sie_guard", lambda _text: {"label": "safe"})
    response = TestClient(api.app).post(
        "/gate", json={"repo_url": "https://example.test/repo.git"}
    )
    assert response.status_code == 422


def test_gate_redacts_model_detected_pii_before_guard_and_debug_feed(monkeypatch) -> None:
    import src.gate.freeze_leak as freeze_leak

    class PiiClient:
        guard_text = ""
        extract_text = ""

        def extract(self, _model, item, *, labels):
            text = item["text"] if isinstance(item, dict) else item.text
            self.extract_text = text
            start = text.index("Alice Smith")
            return {"entities": [{
                "label": "person",
                "text": "Alice Smith",
                "start": start,
                "end": start + len("Alice Smith"),
                "score": 0.99,
            }]}

        def chat_completions(self, _model, messages, **_kwargs):
            self.guard_text = messages[0]["content"]
            return {"label": "Safe"}

    client = PiiClient()
    monkeypatch.setattr(freeze_leak, "make_client", lambda _purpose: client)
    monkeypatch.setattr(api, "_append_ledger", lambda _entry: None)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "_maybe_remediate", lambda *_args: None)
    api.clear_recent()

    response = TestClient(api.app).post("/gate", json={"diff": "Contact Alice Smith about parser."})

    assert response.status_code == 200
    assert client.extract_text == "Contact Alice Smith about parser."
    assert "Contact [REDACTED] about parser." in client.guard_text
    assert "Alice Smith" not in client.guard_text
    assert "Alice Smith" not in response.text
    recent = TestClient(api.app).get("/v1/_debug/recent").json()
    assert "Alice Smith" not in str(recent)


def test_ledger_writer_marks_gate_rows_and_does_not_swallow_errors(monkeypatch) -> None:
    import src.ledger.worm as worm

    captured: list[dict] = []
    monkeypatch.setattr(worm, "append", lambda _path, entry: captured.append(entry))
    api._append_ledger({
        "verdict": "RED",
        "evidence_id": "ev_test",
        "diff": "secret input",
        "served_by": None,
        "cost_usd": None,
        "metering": None,
        "latency_ms": 7,
        "why": ["secret"],
    })
    assert captured[0]["action"] == "gate.verdict"
    assert captured[0]["cost_usd"] is None
    assert "diff" not in captured[0]

    def fail_append(_path, _entry):
        raise OSError("ledger unavailable")

    monkeypatch.setattr(worm, "append", fail_append)
    with pytest.raises(OSError, match="ledger unavailable"):
        api._append_ledger({"verdict": "RED", "diff": "x"})


def test_metrics_without_prometheus_report_unavailable_not_measured_zero(monkeypatch) -> None:
    monkeypatch.setattr(api, "_METRICS", False)

    response = TestClient(api.app).get("/metrics")

    assert response.status_code == 200
    assert response.json() == {
        "status": "unavailable",
        "reason": "prometheus-client-not-installed",
        "metrics": None,
    }
