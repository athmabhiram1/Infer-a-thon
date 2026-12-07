from __future__ import annotations
import time
import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.sre.dangling import analyze_webhooks

NESTED_SEQ = "[" * 500 + "]" * 500
NESTED_MAP = "{a: " * 500 + "1" + "}" * 500
ALIAS_BOMB = "a: &a [x,x,x,x,x,x,x,x,x]\nb: &b [*a,*a,*a,*a,*a,*a,*a,*a,*a]\nc: &c [*b,*b,*b,*b,*b,*b,*b,*b,*b]\nd: [*c,*c,*c,*c,*c,*c,*c,*c,*c]\n"
OK = "items: []"


@pytest.mark.parametrize("bad", [NESTED_SEQ, NESTED_MAP, ALIAS_BOMB])
@pytest.mark.parametrize("slot", [0, 1, 2])
def test_hostile_yaml_is_red_parse_error(bad, slot) -> None:
    args = [OK, OK, OK]
    args[slot] = bad
    start = time.monotonic()
    findings = analyze_webhooks(*args)
    assert time.monotonic() - start < 5
    assert findings and all(f["verdict"] == "RED" for f in findings)


@pytest.mark.parametrize("bad", [NESTED_SEQ, NESTED_MAP])
def test_sre_check_and_regate_nested_yaml_red_not_500(bad, tmp_path, monkeypatch) -> None:
    from src.sre import api as sre_api
    monkeypatch.setattr(sre_api, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "a.sqlite3")
    monkeypatch.setattr(sre_api, "BUILDER_ID", "b")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "r")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "tok")
    client = TestClient(app, raise_server_exceptions=False)
    body = {"webhook_yaml": bad, "services_yaml": OK, "endpointslices_yaml": OK}
    checked = client.post("/sre/check", json=body)
    assert checked.status_code == 200
    assert checked.json()["verdict"] == "RED"
    evidence_id = checked.json()["evidence_id"]
    auth = {"X-Approver-ID": "r", "X-Approver-Token": "tok"}
    approved = client.post("/sre/approve", json={"evidence_id": evidence_id, "approved": True}, headers=auth)
    assert approved.status_code == 200
    regate = client.post(
        "/sre/re-gate", json={**body, "evidence_id": evidence_id},
        headers={**auth, "X-Approval-Token": approved.json()["approval_token"]})
    assert regate.status_code == 200
    assert regate.json()["verdict"] == "RED"
