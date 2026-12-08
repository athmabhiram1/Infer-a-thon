"""Dry-run PR comment log: rendering, file safety, /gate wiring, ledger untouched."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.api.main as api
import src.ledger.worm as worm
from src.gate import comment_log
from src.gate.comment_log import read_comment_log, render_comment, write_comment_log

DIFF = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
VERDICT = {
    "verdict": "RED", "why": ["secret in diff", "needs review"],
    "tests_to_run": ["tests/test_a.py"], "owner_to_tag": "alice, @bob",
    "evidence_id": "ev_0123456789ab", "summary": "SECRET-SUMMARY-NOT-RENDERED",
    "agent_loop": {"model": "m", "trace": [], "agent_proposed": "YELLOW",
                   "python_computed": "RED", "agreement": False},
}


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("BATONGATE_COMMENT_LOG", raising=False)
    ledger = tmp_path / "audit.jsonl"
    original = worm.append
    monkeypatch.setattr(worm, "append", lambda _p, e: original(str(ledger), e))
    from src.api.readiness import write_prewarm_receipt
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "clean", "metering": []})
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)
    return tmp_path, ledger


def test_render_content():
    md = render_comment(VERDICT)
    assert "dry run, not posted" in md
    assert "RED" in md and "secret in diff" in md and "`tests/test_a.py`" in md
    assert "@alice @bob" in md and "ev_0123456789ab" in md
    assert "agent proposed YELLOW" in md and "python computed RED" in md and "disagreement" in md
    assert "SECRET-SUMMARY-NOT-RENDERED" not in md


def test_render_agent_skipped_and_missing():
    assert "agent_loop: skipped" in render_comment({**VERDICT, "agent_loop": {"skipped": "x"}})
    assert "agent_loop: skipped" in render_comment({**VERDICT, "agent_loop": None})


def test_render_rejects_bad_handles():
    md = render_comment({**VERDICT, "owner_to_tag": "ok, bad handle!<script>"})
    assert "@ok" in md and "<script>" not in md


def test_write_and_read_roundtrip(tmp_path):
    p = write_comment_log("ev_0123456789ab", "hi", base=tmp_path / "c")
    assert p is not None and p.read_text(encoding="utf-8") == "hi"
    assert read_comment_log("ev_0123456789ab", base=tmp_path / "c") == "hi"


@pytest.mark.parametrize("bad", ["../x", "..\\x", "ev_../../etc", "ev_0123456789AB",
                                 "ev_0123456789abc", "", "/abs", "ev_0123456789ab.md"])
def test_path_traversal_rejected(tmp_path, bad):
    assert write_comment_log(bad, "x", base=tmp_path) is None
    assert read_comment_log(bad, base=tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_write_failure_swallowed(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert write_comment_log("ev_0123456789ab", "x", base=blocker / "sub") is None


def test_env_off_returns_none(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BATONGATE_COMMENT_LOG", "off")
    assert comment_log.would_post(VERDICT) is None
    assert not (tmp_path / "runs").exists()


def test_gate_fills_would_post_and_unchanged(env, monkeypatch):
    tmp, ledger = env
    c = TestClient(api.app)
    on = c.post("/gate", json={"diff": DIFF}).json()
    assert on["would_post"] and "dry run, not posted" in on["would_post"]
    assert (tmp / "runs" / "comments" / f"{on['evidence_id']}.md").read_text(encoding="utf-8") == on["would_post"]
    got = c.get(f"/v1/comments/{on['evidence_id']}")
    assert got.status_code == 200 and got.text == on["would_post"]
    monkeypatch.setenv("BATONGATE_COMMENT_LOG", "off")
    off = c.post("/gate", json={"diff": DIFF}).json()
    assert off["would_post"] is None
    for k in ("verdict", "evidence_id", "why", "tests_to_run", "owner_to_tag"):
        assert on[k] == off[k]


def test_ledger_row_keys_unchanged(env):
    _, ledger = env
    TestClient(api.app).post("/gate", json={"diff": DIFF})
    row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[-1])
    assert "would_post" not in json.dumps(row)
    assert set(row["entry"]) == {"action", "verdict", "evidence_id", "input_sha256", "served_by",
                                 "cost_usd", "metering", "latency_ms", "why"}


@pytest.mark.parametrize("bad", ["..%2F..%2Fetc", "ev_zzzzzzzzzzzz", "ev_0123456789ab"])
def test_comments_endpoint_404(env, bad):
    assert TestClient(api.app).get(f"/v1/comments/{bad}").status_code == 404
