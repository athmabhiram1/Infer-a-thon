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

# ---------------------------------------------------------------- severity gate
GDIFF = ("diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n@@ -1,1 +1,6 @@\n x = 0\n"
         "+one = 1\n+two = 2\n+three = 3\n+four = 4\n+five = 5\n")
FAKE_AWS = "AKIA" + "IOSFODNN7EXAMPLE"


def _v(why, color="YELLOW"):
    return {"verdict": color, "why": why, "evidence_id": "ev_0123456789ab"}


def test_finding_kept_with_file_line_evidence_and_policy_ref():
    md = render_comment(_v(["rule_a:src/a.py:3"]), GDIFF)
    assert "**Findings**" in md
    assert "`src/a.py:3`" in md and "`two = 2`" in md and "policy: `rule_a`" in md
    assert "omitted" not in md


def test_finding_without_locatable_evidence_is_dropped():
    # wrong line, wrong file, and no diff at all: none can be quoted verbatim
    for why, diff in ((["rule_a:src/a.py:99"], GDIFF), (["rule_a:other.py:3"], GDIFF),
                      (["rule_a:src/a.py:3"], None), (["no_location_code"], GDIFF)):
        md = render_comment(_v(why), diff)
        assert "**Findings**" not in md and "omitted" not in md


def test_cap_three_drops_lowest_severity_first():
    why = [f"rule_{i}:src/a.py:{i + 1}" for i in range(1, 6)]  # lines 2..6
    kept, omitted = comment_log.findings_from(_v(why, "YELLOW"), GDIFF)
    assert len(kept) == 3 and omitted == 2
    # mixed severities: the known high-severity rule outranks later medium ones
    why = ["rule_a:src/a.py:2", "rule_b:src/a.py:3", "rule_c:src/a.py:4",
           "auth_missing_empty_credential_guard:src/a.py:6"]
    kept, omitted = comment_log.findings_from(_v(why, "YELLOW"), GDIFF)
    assert [f["rule"] for f in kept] == ["auth_missing_empty_credential_guard", "rule_a", "rule_b"]
    assert omitted == 1
    md = render_comment(_v(why, "YELLOW"), GDIFF)
    section = md.split("**Findings**")[1].split("**Tests to run**")[0]
    assert "1 findings omitted (below severity cap)" in section and "rule_c" not in section


def test_secret_evidence_never_echoed():
    diff = GDIFF.replace("two = 2", f"key = '{FAKE_AWS}'")
    md = render_comment(_v(["rule_a:src/a.py:3"], "RED"), diff)
    assert FAKE_AWS not in md and comment_log.REDACTED in md
    assert "AKIA" not in md


def test_evidence_is_single_line_bounded_and_backtick_safe():
    diff = GDIFF.replace("two = 2", "x = `" + "y" * 400)
    md = render_comment(_v(["rule_a:src/a.py:3"]), diff)
    line = next(ln for ln in md.splitlines() if ln.startswith("- [medium]"))
    assert "..." in line and len(line) < 300 and line.count("`") == 6


def test_gate_surfaces_auth_finding_end_to_end(env, monkeypatch):
    import src.gate.router as router
    root = Path(__file__).resolve().parents[1]
    risky = (root / "fixtures" / "prs" / "fastapi-11560-risky.diff").read_text(encoding="utf-8")
    monkeypatch.setattr(api, "sie_guard", lambda _d: {"label": "safe"})
    monkeypatch.setattr(router, "rerank_hint", lambda q, c, rules: {
        **router.exemplar_hint(q, list(c), path="NUL"), "metering": []})
    body = TestClient(api.app).post("/gate", json={"diff": risky}).json()
    assert body["verdict"] == "RED"
    assert "**Findings**" in body["would_post"]
    assert "policy: `auth_missing_empty_credential_guard`" in body["would_post"]
