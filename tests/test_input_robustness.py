"""Regression tests: hostile JSON bodies must never produce a 500."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

JSON = {"content-type": "application/json"}
SURROGATE = '"abc\\ud800def"'  # JSON text holding a lone surrogate escape


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("path,body", [
    ("/gate", '{"diff":' + SURROGATE + "}"),
    ("/gate", '{"pr_url":' + SURROGATE + "}"),
    ("/gate/recheck", '{"diff":' + SURROGATE + ',"proposal_id":"p"}'),
    ("/v1/github/pr", '{"url":' + SURROGATE + "}"),
    ("/sre/check", '{"webhook_yaml":' + SURROGATE + ',"services_yaml":"a","endpointslices_yaml":"a"}'),
    ("/sre/approve", '{"evidence_id":' + SURROGATE + ',"approved":true}'),
    ("/sre/re-gate", '{"evidence_id":' + SURROGATE + "}"),
])
def test_lone_surrogate_gets_422_not_500(client, path, body) -> None:
    resp = client.post(path, content=body, headers=JSON)
    assert resp.status_code == 422
    assert "detail" in resp.json()


def test_lone_surrogate_on_verify_is_not_500(client) -> None:
    resp = client.post("/v1/verify", content='{"decision_id":' + SURROGATE + "}", headers=JSON)
    assert resp.status_code < 500


def test_validation_error_shape_unchanged(client) -> None:
    resp = client.post("/gate", json={"diff": ""})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][0] == "body"


DEEP_ARRAY = "[" * 100000 + "]" * 100000
DEEP_OBJECT = '{"a":' * 50000 + "1" + "}" * 50000


@pytest.mark.parametrize("body", [DEEP_ARRAY, DEEP_OBJECT], ids=["deep_array", "deep_object"])
def test_verify_deeply_nested_json_is_400(client, body) -> None:
    resp = client.post("/v1/verify", content=body, headers=JSON)
    assert resp.status_code == 400


@pytest.mark.parametrize("path", ["/gate", "/gate/recheck", "/v1/github/pr"])
@pytest.mark.parametrize("body", [DEEP_ARRAY, DEEP_OBJECT], ids=["deep_array", "deep_object"])
def test_other_json_routes_deeply_nested_never_500(client, path, body) -> None:
    resp = client.post(path, content=body, headers=JSON)
    assert resp.status_code in (400, 422)
