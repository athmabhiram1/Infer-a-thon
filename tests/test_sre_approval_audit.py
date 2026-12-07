from __future__ import annotations
import json
import subprocess
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from src.api import read_routes
from src.api.main import app
from src.gate.approval import _token_digest
from src.ledger.evidence import collect_run_evidence
from src.ledger.worm import append, verify, verify_detail
from tests.test_sre_api import ca_bundle
import yaml

AUTH = {"X-Approver-ID": "human-reviewer", "X-Approver-Token": "approval-secret-for-test"}


def _payload() -> dict:
    webhook = {
        "apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingWebhookConfiguration",
        "metadata": {"name": "guard"},
        "webhooks": [{"name": "guard.example.test", "failurePolicy": "Fail",
                      "clientConfig": {"service": {"name": "guard-svc", "namespace": "default"},
                                       "caBundle": ca_bundle()},
                      "rules": [{"apiGroups": [""], "resources": ["pods"]}]}],
    }
    return {"webhook_yaml": yaml.safe_dump(webhook), "services_yaml": "items: []",
            "endpointslices_yaml": "items: []"}


def test_approval_granted_and_regate_approver_are_audited(tmp_path, monkeypatch) -> None:
    from src.sre import api as sre_api
    audit = tmp_path / "audit.jsonl"
    monkeypatch.setattr(sre_api, "APPROVAL_DB", tmp_path / "approvals.sqlite3")
    monkeypatch.setattr(sre_api, "AUDIT_LOG", audit)
    monkeypatch.setattr(sre_api, "BUILDER_ID", "builder-service")
    monkeypatch.setattr(sre_api, "APPROVER_ID", "human-reviewer")
    monkeypatch.setattr(sre_api, "APPROVER_TOKEN", "approval-secret-for-test")
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(audit))
    client = TestClient(app)
    payload = _payload()
    append(str(audit), {"action": "gate.verdict", "verdict": "GREEN", "evidence_id": "ev_a", "why": []})
    append(str(audit), {"action": "gate.verdict", "verdict": "RED", "evidence_id": "ev_b", "why": []})
    evidence_id = client.post("/sre/check", json=payload).json()["evidence_id"]
    issued = client.post("/sre/approve", json={"evidence_id": evidence_id, "approved": True}, headers=AUTH)
    assert issued.status_code == 200
    token = issued.json()["approval_token"]
    regated = client.post("/sre/re-gate", json={**payload, "evidence_id": evidence_id},
                          headers={**AUTH, "X-Approval-Token": token})
    assert regated.status_code == 200

    raw = audit.read_text(encoding="utf-8")
    assert token not in raw and _token_digest(token) not in raw
    entries = [json.loads(line)["entry"] for line in raw.splitlines()]
    granted = [e for e in entries if e["action"] == "approval.granted"]
    assert len(granted) == 1
    g = granted[0]
    assert g["evidence_id"] == evidence_id and g["approver_id"] == "human-reviewer"
    assert g["builder_id"] == "builder-service" and g["ttl_seconds"] == 120 and g["expires_at"]
    assert not {"approval_token", "token", "token_digest"} & set(g)
    regate = [e for e in entries if e["action"] == "sre.re-gate"][0]
    assert regate["approver_id"] == "human-reviewer"

    # chain and every consumer still work
    assert verify(str(audit)) and verify_detail(str(audit))["valid"]
    assert subprocess.run([sys.executable, "scripts/verify_chain.py", str(audit)],
                          capture_output=True).returncode == 0
    listing = client.get("/v1/decisions").json()
    assert {r["evidence_id"] for r in listing["items"]} == {"ev_a", "ev_b"}
    ev = collect_run_evidence(run_id="r1", worm_path=str(audit),
                              prewarm_path=str(tmp_path / "none.json"),
                              prewarm_detail_path=str(tmp_path / "none2.json"),
                              manifest_path=str(tmp_path / "none3.json"))
    assert ev["worm"]["chain_valid"] is True
    assert {d["action"] for d in ev["demo"]} == {"GREEN", "RED", "SRE"}
    verified = client.post("/v1/verify", json=ev)
    assert verified.status_code == 200
    assert "approval.granted" not in {d.get("ledger_action") for d in ev["demo"]}

