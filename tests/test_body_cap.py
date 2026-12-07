from __future__ import annotations
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
import src.api.main as api
from src.api.body_cap import MAX_BODY_BYTES
from src.api.readiness import write_prewarm_receipt

ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "clean", "metering": []})
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    monkeypatch.setattr(api, "_append_ledger", lambda _e: None)
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(api.app, raise_server_exceptions=False)


@pytest.fixture()
def no_sie(monkeypatch) -> list:
    calls: list = []

    def boom(*a, **k):
        calls.append(a)
        raise AssertionError("SIE reached")
    for name in ("sie_guard", "sie_narrate", "sie_decide", "sie_leak"):
        monkeypatch.setattr(api, name, boom)
    return calls


BIG = json.dumps({"diff": "a" * (MAX_BODY_BYTES + 1)})
ROUTES = ["/gate", "/gate/recheck", "/v1/github/pr", "/sre/check", "/sre/approve", "/sre/re-gate"]


@pytest.mark.parametrize("path", ROUTES)
def test_oversize_content_length_is_413_before_parse(client, no_sie, path) -> None:
    resp = client.post(path, content=BIG, headers={"content-type": "application/json", **ORIGIN})
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "payload_too_large"
    assert resp.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert no_sie == []


def test_oversize_chunked_without_content_length_is_413(client, no_sie) -> None:
    def chunks():
        piece = b"x" * 65536
        yield b'{"diff":"'
        for _ in range(10):
            yield piece
        yield b'"}'
    resp = client.post("/gate", content=chunks(), headers={"content-type": "application/json"})
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "payload_too_large"
    assert no_sie == []


def test_small_chunked_body_passes_through(client) -> None:
    def chunks():
        yield b'{"diff":'
        yield b'""}'
    resp = client.post("/gate", content=chunks(), headers={"content-type": "application/json"})
    assert resp.status_code == 422  # reached validation: body was replayed intact


def test_128kib_diff_still_reaches_policy_veto(client) -> None:
    diff = "a" * (128 * 1024 + 1)
    resp = client.post("/gate", json={"diff": diff})
    assert resp.status_code == 200
    body = resp.json()
    assert body["verdict"] == "RED"
    assert "input_too_large" in " ".join(body["why"])


def test_body_exactly_at_cap_is_accepted(client) -> None:
    raw = b'{"diff":"' + b"a" * (MAX_BODY_BYTES - len('{"diff":""}')) + b'"}'
    assert len(raw) == MAX_BODY_BYTES
    resp = client.post("/gate", content=raw, headers={"content-type": "application/json"})
    assert resp.status_code == 200


def test_get_and_cors_preflight_unaffected(client) -> None:
    pre = client.options("/gate", headers={**ORIGIN, "Access-Control-Request-Method": "POST",
                                           "Access-Control-Request-Headers": "content-type"})
    assert pre.status_code == 200
    assert pre.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert client.get("/healthz").status_code == 200


def test_verify_keeps_its_own_1mb_cap(client) -> None:
    mid = json.dumps({"decision_id": "x" * (MAX_BODY_BYTES + 10)})
    assert client.post("/v1/verify", content=mid, headers={"content-type": "application/json"}).status_code == 200
    huge = json.dumps({"decision_id": "x" * (1024 * 1024 + 10)})
    assert client.post("/v1/verify", content=huge, headers={"content-type": "application/json"}).status_code == 413
