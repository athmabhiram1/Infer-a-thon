"""Lane B: /gate wiring + metering + debug feed. Helper-level only — no TestClient."""
import json
import os
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

from src.api.main import (  # noqa: E402
    ACTION_TO_VERDICT,
    build_verdict,
    clear_recent,
    cost_exceeds_budget,
    cost_from_request,
    get_recent,
    make_evidence_id,
    map_verdict,
    record_recent,
    served_by_from_request,
    app,
)
import src.api.main as api  # noqa: E402
import src.ledger.worm as worm  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_route_ledger(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Keep route tests on a temporary WORM ledger, never the repository receipt."""
    repository_ledger = Path(ROOT) / "ledger" / "audit.jsonl"
    before = repository_ledger.read_bytes() if repository_ledger.exists() else None
    test_ledger = tmp_path / "audit.jsonl"
    original_append = worm.append

    def append_to_test_ledger(_path: str, entry: dict) -> dict:
        return original_append(str(test_ledger), entry)

    monkeypatch.setattr(worm, "append", append_to_test_ledger)
    from src.api.readiness import PrewarmModel, write_prewarm_receipt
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
    yield test_ledger

    after = repository_ledger.read_bytes() if repository_ledger.exists() else None
    assert after == before, "API tests must not modify ledger/audit.jsonl"


def test_policy_action_to_verdict_color():
    assert ACTION_TO_VERDICT == {"allow": "GREEN", "redact": "YELLOW", "block": "RED"}
    assert map_verdict("allow") == "GREEN"
    assert map_verdict("redact") == "YELLOW"
    assert map_verdict("block") == "RED"


def test_unknown_action_fails_closed_to_red():
    assert map_verdict("quarantine") == "RED"
    assert map_verdict("") == "RED"
    assert map_verdict("ALLOW") == "RED"


def test_ring_buffer_caps_at_20():
    clear_recent()
    for i in range(25):
        record_recent({"id": f"ev_{i:012d}", "verdict": "GREEN", "why": [],
                       "served_by": None, "cost": 0.0, "latency": i})
    rows = get_recent()
    assert len(rows) == 20
    assert rows[0]["latency"] == 5  # oldest dropped
    assert rows[-1]["latency"] == 24
    clear_recent()


def test_ring_buffer_row_shape():
    clear_recent()
    row = record_recent({"id": "ev_abc", "verdict": "RED", "why": ["secret"],
                         "served_by": None, "cost": 0.0, "latency": 3})
    assert set(row) == {"id", "verdict", "why", "served_by", "cost", "metering", "latency"}
    clear_recent()


def test_evidence_id_format():
    eid = make_evidence_id("def foo(): pass", "GREEN")
    assert re.fullmatch(r"ev_[0-9a-f]{12}", eid), eid
    assert make_evidence_id("a", "GREEN") != make_evidence_id("b", "GREEN")
    assert make_evidence_id("a", "GREEN") != make_evidence_id("a", "RED")
    assert make_evidence_id("a", "GREEN") == make_evidence_id("a", "GREEN")


def test_served_by_null_when_sie_absent():
    assert served_by_from_request(None) is None
    assert served_by_from_request({}) is None
    assert served_by_from_request({"request": None}) is None
    assert served_by_from_request({"request": {}}) is None
    assert served_by_from_request({"request": {"served_by": "bogus"}}) == "bogus"


def test_served_by_maps_known_tokens():
    assert served_by_from_request({"request": {"served_by": "local"}}) == "local"
    assert served_by_from_request({"request": {"served_by": "dedicated"}}) == "dedicated"
    assert served_by_from_request({"request": {"served_by": "remote"}}) == "remote"
    assert served_by_from_request({"request": {"served_by": "relay"}}) == "relay"


def test_cost_is_unknown_without_an_explicit_usd_value():
    assert cost_from_request(None) is None
    assert cost_from_request({}) is None
    assert cost_from_request({"request": {"served_by": None}}) is None
    # Credits are provider units, not dollars. They must not be relabelled.
    assert cost_from_request({"request": {"credits_debited": 0.018}}) is None
    assert cost_from_request({"request": {"cost_usd": 0.018}}) == 0.018


@pytest.mark.parametrize("invalid_cost", [float("nan"), float("inf"), float("-inf"), -0.01, "0.01"])
def test_invalid_provider_cost_is_unknown_for_single_and_multiple_calls(invalid_cost):
    single = {"request": {"cost_usd": invalid_cost}}
    multiple = {"request": {"calls": [{"cost_usd": invalid_cost}]}}
    assert cost_from_request(single) is None
    assert cost_from_request(multiple) is None


def test_overflowed_cost_aggregate_is_unknown_but_still_over_budget() -> None:
    request = {"request": {"calls": [
        {"cost_usd": 1e308},
        {"cost_usd": 1e308},
    ]}}

    assert cost_from_request(request) is None
    assert cost_exceeds_budget(request, budget_cents=20) is True


def test_build_verdict_fail_closed_offline():
    clear_recent()
    res = build_verdict("def foo():\n    return 1\n", remediate_fn=None,
                        guard_fn=lambda _text: {"label": "error", "raw": {}})
    assert res["verdict"] == "RED"  # no SIE vote => guard error => BLOCK
    assert res["served_by"] is None
    assert res["cost_usd"] is None
    assert re.fullmatch(r"ev_[0-9a-f]{12}", res["evidence_id"])
    assert isinstance(res["latency_ms"], int)
    clear_recent()


def test_build_verdict_quarantine_never_green():
    clear_recent()
    res = build_verdict("not python at all {{{", sie_results={"guard_label": "safe"},
                        remediate_fn=None)
    assert res["verdict"] == "YELLOW"  # guard allows, AST unknown => quarantine
    clear_recent()


def test_build_verdict_rejects_unverified_remediation_results():
    callbacks = [
        {"verdict": "GREEN", "test_path": "test_placeholder.py", "pytest_rc": 0,
         "placeholder": True},
        {"verdict": "GREEN", "test_path": "test_fix.py"},
        {"verdict": "GREEN", "test_path": "test_fix.py", "pytest_rc": 1},
        {"verdict": "GREEN"},
        # A callback can self-assert every evidence field without doing the work.
        {"verdict": "GREEN", "test_path": "tests/test_format.py", "pytest_rc": 0,
         "candidate_applied": True, "placeholder_test": False,
         "gate_rechecked": True, "gate_verdict": "GREEN"},
    ]

    for callback_result in callbacks:
        fake = lambda diff, tests, sandbox, rules, result=callback_result: result
        res = build_verdict("not python at all {{{", sie_results={"guard_label": "safe"},
                            remediate_fn=fake)
        assert res["verdict"] == "YELLOW"
        assert any("remediation pending" in reason for reason in res["why"])


def test_no_new_third_party_imports_in_api():
    src = open(os.path.join(ROOT, "src", "api", "main.py")).read()
    assert "import sie_sdk" not in src and "from sie_sdk" not in src
    assert "import httpx" not in src


def test_gate_calls_injected_sie_guard_and_preserves_request_metering(
    monkeypatch, isolated_route_ledger: Path
):

    calls = []

    def fake_guard(diff):
        calls.append(diff)
        return {
            "label": "safe",
            "raw": {"request": {"served_by": "relay", "credits_debited": 7,
                                "usage": {"input_tokens": 12}}},
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})
    assert response.status_code == 200
    assert calls == ["def x(): pass"]
    body = response.json()
    assert body["metering"] == {"served_by": "relay", "credits_debited": 7,
                                 "usage": {"input_tokens": 12}}
    assert body["cost_usd"] is None
    assert response.headers["x-batongate-route"]
    assert worm.verify(str(isolated_route_ledger))


def test_gate_records_guard_and_rerank_provider_metering(
    monkeypatch, isolated_route_ledger: Path
):
    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [
                {"served_by": "local", "credits_debited": 1, "cost_usd": 0.001},
                {"served_by": "local", "credits_debited": 2, "cost_usd": 0.002},
            ],
        }

    def fake_score(*_args, **_kwargs) -> dict:
        return {
            "scores": [0.9, 0.1],
            "top": "display_count",
            "margin": 0.8,
            "served": True,
            "served_by": "local",
            "model": "Qwen/Qwen3-Reranker-4B",
            "request": {"served_by": "local", "credits_debited": 3, "cost_usd": 0.003},
        }

    from src.gate import sie_client

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    monkeypatch.setattr(sie_client, "score_rerank", fake_score)
    diff = """\
def clamp_count(value: int) -> int:
    return max(0, value)

def display_count(value: int) -> int:
    return clamp_count(value) + 1
"""
    response = TestClient(app).post("/gate", json={"diff": diff, "budget_cents": 20})

    assert response.status_code == 200
    body = response.json()
    assert body["metering"] == {"calls": [
        {"served_by": "local", "credits_debited": 1, "cost_usd": 0.001},
        {"served_by": "local", "credits_debited": 2, "cost_usd": 0.002},
        {"served_by": "local", "credits_debited": 3, "cost_usd": 0.003},
    ]}
    assert body["served_by"] == "local"
    assert body["cost_usd"] == pytest.approx(0.006)
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] == body["metering"]


def test_mixed_provider_routes_are_unknown() -> None:
    request = {"request": {"calls": [
        {"served_by": "local", "cost_usd": 0.001},
        {"served_by": "relay", "cost_usd": 0.002},
    ]}}
    assert served_by_from_request(request) is None
    assert cost_from_request(request) == pytest.approx(0.003)


def test_gate_preserves_score_metadata_when_score_payload_is_malformed(
    monkeypatch, isolated_route_ledger: Path
):
    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [
                {"served_by": "local", "credits_debited": 1},
                {"served_by": "local", "credits_debited": 2},
            ],
        }

    def malformed_score(*_args, **_kwargs) -> dict:
        return {
            "scores": [],
            "top": None,
            "margin": 0.0,
            "served": False,
            "served_by": None,
            "model": "Qwen/Qwen3-Reranker-4B",
            "request": {"served_by": "local", "credits_debited": 3, "cost_usd": 0.003},
        }

    from src.gate import sie_client

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    monkeypatch.setattr(sie_client, "score_rerank", malformed_score)
    diff = """\
def child() -> int:
    return 1

def parent() -> int:
    return child()
"""
    response = TestClient(app).post("/gate", json={"diff": diff})

    assert response.status_code == 200
    body = response.json()
    assert body["metering"]["calls"][-1] == {
        "served_by": "local", "credits_debited": 3, "cost_usd": 0.003
    }
    assert body["served_by"] == "local"
    assert body["cost_usd"] is None
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] == body["metering"]


@pytest.mark.parametrize("invalid_cost", [float("nan"), float("inf"), float("-inf"), -0.01, "0.01"])
def test_gate_drops_invalid_provider_cost_before_api_and_worm(
    monkeypatch, isolated_route_ledger: Path, invalid_cost
):
    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{"served_by": "local", "cost_usd": invalid_cost}],
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    body = response.json()
    assert body["cost_usd"] is None
    assert body["metering"] == {"calls": [{"served_by": "local"}]}
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    entry = records[-1]["entry"]
    assert entry["cost_usd"] is None
    assert entry["metering"] == body["metering"]


def test_gate_vetoes_overflowed_known_cost_and_records_unknown_total(
    monkeypatch, isolated_route_ledger: Path
):
    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [
                {"served_by": "local", "cost_usd": 1e308},
                {"served_by": "local", "cost_usd": 1e308},
            ],
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass", "budget_cents": 20})

    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "RED"
    assert "budget veto: cum_cost over budget" in body["why"]
    assert body["cost_usd"] is None
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["cost_usd"] is None


def test_gate_drops_huge_integer_cost_before_api_and_worm(
    monkeypatch, isolated_route_ledger: Path
):
    huge_cost = 10 ** 10000

    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{"served_by": "local", "cost_usd": huge_cost}],
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    body = response.json()
    assert body["cost_usd"] is None
    assert body["metering"] == {"calls": [{"served_by": "local"}]}
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] == body["metering"]


@pytest.mark.parametrize("invalid_usage", [
    {"input_tokens": float("nan")},
    {"nested": {"opaque": object()}},
])
def test_gate_drops_non_json_provider_metadata_before_api_and_worm(
    monkeypatch, isolated_route_ledger: Path, invalid_usage
):
    huge_credits = 10 ** 10000

    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{
                "served_by": "local",
                "credits_debited": huge_credits,
                "usage": invalid_usage,
                "upstream": object(),
                "fallback_reason": {"opaque": object()},
            }],
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    body = response.json()
    assert body["metering"] == {"calls": [{"served_by": "local"}]}
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] == body["metering"]


def test_gate_preserves_approved_numeric_provider_usage(monkeypatch, isolated_route_ledger: Path):
    usage = {"input_tokens": 12, "breakdown": {"cached": 2}, "modes": ["guard"]}

    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{
                "served_by": "local",
                "credits_debited": 3,
                "usage": usage,
            }],
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    assert response.json()["metering"] == {"calls": [{
        "served_by": "local",
        "credits_debited": 3,
        "usage": {"input_tokens": 12},
    }]}


def test_gate_rejects_oversized_call_receipt_before_api_and_worm(
    monkeypatch, isolated_route_ledger: Path
):
    from src.gate.metering import MAX_METERING_CALLS

    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{"served_by": "local"}] * (MAX_METERING_CALLS + 1),
        }

    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    assert response.json()["metering"] is None
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] is None


def test_gate_fails_closed_when_sie_adapter_errors(monkeypatch):
    def failed_guard(_diff):
        raise RuntimeError("offline")

    monkeypatch.setattr(api, "sie_guard", failed_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})
    assert response.status_code == 200
    assert response.json()["verdict"] == "RED"


def test_gate_rejects_missing_input():
    response = TestClient(app).post("/gate", json={})
    assert response.status_code == 422


def test_model_status_is_not_loaded_without_probe_evidence(monkeypatch):
    # The autouse fixture publishes a prewarm receipt; remove it so no evidence remains.
    monkeypatch.setattr(api, "_current_prewarm_status", lambda: None)
    monkeypatch.setattr(api, "_MODEL_PROBES", {})
    response = TestClient(app).get("/v1/models/BAAI/bge-m3/status")
    assert response.status_code == 200
    assert response.json()["state"] != "loaded"


def test_gate_exposes_only_approved_guard_usage_counters_in_all_receipt_sinks(
    monkeypatch, isolated_route_ledger: Path
):
    expected_metering = {
        "calls": [{
            "served_by": "local",
            "credits_debited": 3,
            "usage": {
                "input_tokens": 8,
                "output_tokens": 5,
                "prompt_tokens": 7,
                "completion_tokens": 4,
                "total_tokens": 12,
                "credits_charged": 2,
                "pairs": 3,
                "content_input_tokens": 6,
            },
        }],
    }

    def fake_guard(_diff: str) -> dict:
        return {
            "label": "safe",
            "metering": [{
                "served_by": "local",
                "credits_debited": 3,
                "usage": {
                    "input_tokens": 8,
                    "output_tokens": 5,
                    "prompt_tokens": 7,
                    "completion_tokens": 4,
                    "total_tokens": 12,
                    "credits_charged": 2,
                    "pairs": 3,
                    "content_input_tokens": 6,
                    "debug_echo": "provider diagnostic text",
                    "nested": {"detail": "must not persist"},
                },
            }],
        }

    clear_recent()
    monkeypatch.setattr(api, "sie_guard", fake_guard)
    response = TestClient(app).post("/gate", json={"diff": "def x(): pass"})

    assert response.status_code == 200
    assert response.json()["metering"] == expected_metering
    assert TestClient(app).get("/v1/_debug/recent").json()["requests"][-1]["metering"] == expected_metering
    records = [json.loads(line) for line in isolated_route_ledger.read_text().splitlines()]
    assert records[-1]["entry"]["metering"] == expected_metering
    clear_recent()
