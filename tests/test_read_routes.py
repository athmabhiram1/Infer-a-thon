"""Read-only cockpit routes: decisions, chain verify, evals, models, stages."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api import read_routes
from src.api.readiness import PrewarmModel
from src.ledger import worm

RAW_DIFF = "diff --git a/secret.py b/secret.py\n+PASSWORD_RAW_MARKER = 'hunter2'\n"


def _entry(i: int, action: str = "gate.verdict") -> dict:
    return {
        "action": action,
        "verdict": ["GREEN", "YELLOW", "RED"][i % 3],
        "evidence_id": f"ev_{i:012x}",
        "input_sha256": f"{i:064x}",
        "served_by": "sie",
        "cost_usd": None,
        "metering": None,
        "latency_ms": 100 + i,
        "why": [f"reason-{i}"],
        # Fields that must never leave the API:
        "diff": RAW_DIFF,
        "input_text": RAW_DIFF,
    }


@pytest.fixture
def ledger(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "audit.jsonl"
    for i in range(7):
        worm.append(str(path), _entry(i))
    worm.append(str(path), _entry(99, action="sre.check"))  # non-gate row, must be skipped
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(path))
    return path


@pytest.fixture
def client() -> TestClient:
    return TestClient(api_main.app)


def test_decisions_newest_first_and_head(client, ledger):
    body = client.get("/v1/decisions").json()
    seqs = [item["seq"] for item in body["items"]]
    assert seqs == [6, 5, 4, 3, 2, 1, 0]  # sre.check at seq 7 excluded
    assert body["next_before_seq"] is None
    assert body["head_hash"] == worm.head_hash(str(ledger))
    first = body["items"][0]
    assert set(first) >= {"seq", "evidence_id", "verdict", "why", "served_by", "cost_usd",
                          "latency_ms", "entry_hash", "prev_hash"}
    assert first["verdict"] == "GREEN" and first["why"] == ["reason-6"]


def test_decisions_pagination(client, ledger):
    page1 = client.get("/v1/decisions?limit=3").json()
    assert [i["seq"] for i in page1["items"]] == [6, 5, 4]
    assert page1["next_before_seq"] == 4
    page2 = client.get("/v1/decisions?limit=3&before_seq=4").json()
    assert [i["seq"] for i in page2["items"]] == [3, 2, 1]
    assert page2["next_before_seq"] == 1
    page3 = client.get("/v1/decisions?limit=3&before_seq=1").json()
    assert [i["seq"] for i in page3["items"]] == [0]
    assert page3["next_before_seq"] is None


def test_decisions_limit_bounds(client, ledger):
    assert client.get("/v1/decisions?limit=201").status_code == 422
    assert client.get("/v1/decisions?limit=0").status_code == 422
    assert client.get("/v1/decisions?limit=200").status_code == 200


def test_decisions_empty_ledger(client, tmp_path, monkeypatch):
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(tmp_path / "missing.jsonl"))
    body = client.get("/v1/decisions").json()
    assert body == {"items": [], "next_before_seq": None, "head_hash": None}


def test_decision_detail_neighbors_and_404(client, ledger):
    mid = client.get(f"/v1/decisions/ev_{3:012x}").json()
    assert mid["seq"] == 3
    assert mid["prev"]["seq"] == 2 and mid["next"]["seq"] == 4
    assert set(mid["prev"]) == {"evidence_id", "seq", "entry_hash"}
    first = client.get(f"/v1/decisions/ev_{0:012x}").json()
    assert first["prev"] is None and first["next"]["seq"] == 1
    last = client.get(f"/v1/decisions/ev_{6:012x}").json()
    assert last["next"] is None
    missing = client.get("/v1/decisions/ev_nope")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/json")


def test_no_raw_diff_leakage(client, ledger):
    texts = [
        client.get("/v1/decisions?limit=200").text,
        client.get(f"/v1/decisions/ev_{2:012x}").text,
    ]
    for text in texts:
        assert "PASSWORD_RAW_MARKER" not in text and "hunter2" not in text
        assert '"diff"' not in text and "input_text" not in text
    assert f"{2:064x}" in texts[1]  # input_sha256 is allowed


def test_ledger_verify_valid(client, ledger):
    body = client.get("/v1/ledger/verify").json()
    assert body == {"valid": True, "entries": 8, "head_hash": worm.head_hash(str(ledger)),
                    "broken_at_seq": None, "reason": None}
    assert body["valid"] == worm.verify(str(ledger))


def test_ledger_verify_tampered(client, ledger):
    lines = ledger.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[3])
    rec["entry"]["verdict"] = "GREEN" if rec["entry"]["verdict"] != "GREEN" else "RED"
    lines[3] = json.dumps(rec, sort_keys=True)
    ledger.chmod(0o644)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    body = client.get("/v1/ledger/verify").json()
    assert body["valid"] is False
    assert body["broken_at_seq"] == 3
    assert body["head_hash"] is None
    assert body["reason"]
    assert worm.verify(str(ledger)) is False


def test_ledger_verify_missing(client, tmp_path, monkeypatch):
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(tmp_path / "none.jsonl"))
    body = client.get("/v1/ledger/verify").json()
    assert body["valid"] is False and body["entries"] == 0 and body["reason"]


def _report(mode: str, stamp: str, n: int = 2) -> dict:
    return {
        "mode": mode, "generated_utc": stamp, "n": n, "verdict_match": n,
        "verdict_match_rate": 1.0,
        "confusion_expected_by_actual": {"GREEN": {"GREEN": n, "YELLOW": 0, "RED": 0}},
        "latency_ms": {"p50": 1.5, "p95": 2.5},
        "cost_usd": {"metered_rows": 0, "unknown_rows": n, "total_known": None},
        "rows": [{"id": f"r{i}", "set": "golden", "expected": "GREEN", "actual": "GREEN",
                  "match": True, "latency_ms": 1.0, "cost_usd": None, "why": ["ok"],
                  "diff": RAW_DIFF} for i in range(n)],
    }


@pytest.fixture
def eval_paths(tmp_path, monkeypatch):
    live, offline = tmp_path / "live.json", tmp_path / "offline.json"
    monkeypatch.setattr(read_routes, "EVAL_LIVE_REPORT", live)
    monkeypatch.setattr(read_routes, "EVAL_OFFLINE_REPORT", offline)
    return live, offline


def test_evals_latest_prefers_newer_live(client, eval_paths):
    live, offline = eval_paths
    live.write_text(json.dumps(_report("live", "2026-12-06T03:20:07Z")), encoding="utf-8")
    offline.write_text(json.dumps(_report("offline", "2026-12-06T03:16:02Z")), encoding="utf-8")
    body = client.get("/v1/evals/latest").json()
    assert body["mode"] == "live" and body["generated_utc"] == "2026-12-06T03:20:07Z"
    assert body["latency_ms"] == {"p50": 1.5, "p95": 2.5}
    assert body["cost_usd"]["total_known"] is None
    assert body["rows"][0]["id"] == "r0" and "diff" not in body["rows"][0]
    assert "PASSWORD_RAW_MARKER" not in json.dumps(body)


def test_evals_latest_picks_newer_offline(client, eval_paths):
    live, offline = eval_paths
    live.write_text(json.dumps(_report("live", "2026-12-06T03:00:00Z")), encoding="utf-8")
    offline.write_text(json.dumps(_report("offline", "2026-12-06T04:00:00Z")), encoding="utf-8")
    assert client.get("/v1/evals/latest").json()["mode"] == "offline"


def test_evals_latest_falls_back_when_live_missing(client, eval_paths):
    _, offline = eval_paths
    offline.write_text(json.dumps(_report("offline", "2026-12-06T04:00:00Z")), encoding="utf-8")
    assert client.get("/v1/evals/latest").json()["mode"] == "offline"


def test_evals_latest_404(client, eval_paths):
    resp = client.get("/v1/evals/latest")
    assert resp.status_code == 404 and "detail" in resp.json()


def test_evals_rows_capped(client, eval_paths, monkeypatch):
    live, _ = eval_paths
    monkeypatch.setattr(read_routes, "MAX_EVAL_ROWS", 3)
    live.write_text(json.dumps(_report("live", "2026-12-06T03:20:07Z", n=5)), encoding="utf-8")
    body = client.get("/v1/evals/latest").json()
    assert len(body["rows"]) == 3 and body["rows_truncated"] is True


def _fake_status(monkeypatch, models):
    status = api_main.PrewarmStatus(
        loaded=True, models=tuple(PrewarmModel(role=r, model_id=m) for r, m in models),
        warm_ms=10, created_at="2026-12-06T03:17:28+00:00")
    monkeypatch.setattr(api_main, "_current_prewarm_status", lambda: status)


def test_models_status_from_receipt(client, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {})
    _fake_status(monkeypatch, [("rerank", "Qwen/Qwen3-Reranker-4B"), ("embed", "BAAI/bge-m3")])
    models = {m["role"]: m for m in client.get("/v1/models").json()}
    assert models["rerank"]["status"] == "loaded"
    assert models["rerank"]["last_probed_utc"] == "2026-12-06T03:17:28+00:00"
    assert models["embed"]["status"] == "loaded"
    assert models["guard_qwen"]["status"] == "not_observed"
    assert models["guard_qwen"]["last_probed_utc"] is None
    groups = {r: m["group"] for r, m in models.items()}
    assert groups["rerank"] == groups["pii_ner"] == groups["guard_qwen"] == groups["embed"] == "gate"
    assert groups["narrate"] == groups["decide"] == "advisory"
    assert groups["rerank_cheap_alt"] == groups["remediate"] == "script"
    assert groups["guard_granite"] == groups["classify"] == "configured"
    assert set(models["rerank"]) == {"id", "role", "sie_call", "group", "purpose",
                                     "code_path", "status", "last_probed_utc"}


def test_models_unknown_without_receipt_or_probe(client, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {})
    monkeypatch.setattr(api_main, "_current_prewarm_status", lambda: None)
    assert {m["status"] for m in client.get("/v1/models").json()} == {"unknown"}


def test_models_status_from_probe(client, monkeypatch):
    monkeypatch.setattr(api_main, "_current_prewarm_status", lambda: None)
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {"Qwen/Qwen3Guard-Gen-4B": {"loaded_at": 1.0}})
    models = {m["role"]: m for m in client.get("/v1/models").json()}
    assert models["guard_qwen"]["status"] == "loaded"
    assert models["guard_qwen"]["last_probed_utc"] == datetime.fromtimestamp(1.0, timezone.utc).isoformat()
    assert models["rerank"]["status"] == "unknown"


def test_model_status_route_matches_models_list_from_receipt(client, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {})
    _fake_status(monkeypatch, [("embed", "BAAI/bge-m3")])
    listed = {m["id"]: m["status"] for m in client.get("/v1/models").json()}
    assert listed["BAAI/bge-m3"] == "loaded"
    body = client.get("/v1/models/BAAI/bge-m3/status").json()
    assert body["state"] == "loaded" and body["loaded"] is True
    assert body["observed_at"] == "2026-12-06T03:17:28+00:00"


def test_model_status_route_unknown_when_receipt_omits_model(client, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {})
    _fake_status(monkeypatch, [("embed", "BAAI/bge-m3")])
    body = client.get("/v1/models/Qwen/Qwen3Guard-Gen-4B/status").json()
    assert body["state"] == "unknown" and body["loaded"] is False


def test_model_status_route_unknown_without_receipt_or_probe(client, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {})
    monkeypatch.setattr(api_main, "_current_prewarm_status", lambda: None)
    assert client.get("/v1/models/BAAI/bge-m3/status").json()["state"] == "unknown"


def test_model_status_route_falls_back_to_probe(client, monkeypatch):
    monkeypatch.setattr(api_main, "_current_prewarm_status", lambda: None)
    monkeypatch.setattr(api_main, "_MODEL_PROBES", {"BAAI/bge-m3": {"loaded_at": 1.0}})
    assert client.get("/v1/models/BAAI/bge-m3/status").json()["state"] == "loaded"


def test_index_lists_new_routes_and_cors(client):
    endpoints = client.get("/").json()["endpoints"]
    for key in ("GET /v1/decisions", "GET /v1/decisions/{evidence_id}", "GET /v1/ledger/verify",
                "GET /v1/evals/latest", "GET /v1/models"):
        assert key in endpoints
    resp = client.get("/v1/decisions", headers={"Origin": "http://localhost:3000"})
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_build_verdict_stages_veto_and_normal():
    veto = api_main.build_verdict("+AKIAIOSFODNN7EXAMPLE = 1\n", remediate_fn=None,
                                  guard_fn=lambda d: {"label": "safe"})
    names = [s["name"] for s in veto["stages"]]
    assert names[0] == "deterministic_veto"
    by_name = {s["name"]: s for s in veto["stages"]}
    assert by_name["guard"]["status"] == "skipped" and by_name["guard"]["ms"] is None
    for stage in veto["stages"]:
        assert stage["status"] in {"passed", "failed", "skipped", "unknown"}
        assert stage["ms"] is None or stage["ms"] >= 0
    ok = api_main.build_verdict("+x = 1\n", remediate_fn=None, guard_fn=lambda d: {"label": "safe"})
    ran = {s["name"]: s for s in ok["stages"]}
    assert ran["guard"]["status"] == "passed" and isinstance(ran["guard"]["ms"], float)
    assert ran["leak_scan"]["status"] == "skipped"
