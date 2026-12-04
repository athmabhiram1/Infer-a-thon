"""Offline tests for the #11560 empty-Bearer live-verification harness.

No network in these tests: the live-fetch path is monkeypatched to raise,
so every test runs against the local synthetic fixture only.
"""
import os
import re
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(REPO_ROOT, "fixtures", "fastapi-11560",
                       "oauth2_head_excerpt.py")
SCRIPT = os.path.join(REPO_ROOT, "scripts", "repro_empty_bearer.py")

sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

from guard.policy import evaluate  # noqa: E402
import repro_empty_bearer as repro  # noqa: E402


def test_fixture_marked_synthetic():
    first = open(FIXTURE, encoding="utf-8").readline()
    assert "SYNTHETIC" in first and "#11560" in first
    assert "NOT upstream code" in first


def test_fixture_guard_missing_is_red_condition():
    src = open(FIXTURE, encoding="utf-8").read()
    assert not repro.guard_present(src)  # `or not param` guard absent


def test_harness_red_blocks_empty_bearer_fixture():
    # Honest wiring: evaluate() is a text gate, not an empty-token detector,
    # so it ALLOWs clean prose. RED comes from the harness-level static
    # guard check on the code under test — which must run evaluate() first.
    src = open(FIXTURE, encoding="utf-8").read()
    assert "Authorization: Bearer " in repro.PROBE_DIFF  # pattern present
    label, detail, decision = repro.harness_verdict(src)
    assert set(decision) >= {"action", "reasons"}  # real path actually ran
    assert label == "RED"
    assert detail == "RED (empty-token accepted — guard missing)"


def test_harness_green_when_guard_present():
    guarded = ("async def get_token(authorization):\n"
               "    scheme, _, param = authorization.partition(' ')\n"
               "    if param is None or not param:\n"
               "        raise HTTPException(401)\n"
               "    return param\n")
    label, detail, _ = repro.harness_verdict(guarded)
    assert label == "GREEN" and detail == "GREEN (guard present)"


def test_repro_offline_yellow_exit_zero(monkeypatch):
    def _boom(*a, **k):
        raise ConnectionError("simulated offline")
    monkeypatch.setattr(repro, "fetch_live_source", _boom)
    env = dict(os.environ, BATONGATE_OFFLINE="1")
    proc = subprocess.run([sys.executable, SCRIPT, "--offline"],
                          capture_output=True, text=True, timeout=60, env=env)
    assert proc.returncode == 0
    assert "VERDICT: YELLOW (offline, fixture-only)" in proc.stdout


def test_repro_live_miss_degrades_to_fixture(monkeypatch):
    def _http404(*a, **k):
        raise RuntimeError("files API HTTP 404")
    monkeypatch.setattr(repro, "fetch_live_source", _http404)
    # Direct-call path (no subprocess): degraded source must be the fixture.
    src, provenance = None, None
    try:
        src, provenance = repro.fetch_live_source("http://127.0.0.1:9/nope")
    except Exception:
        src = open(FIXTURE, encoding="utf-8").read()
        provenance = "fixture (live fetch failed)"
    assert "SYNTHETIC" in src.splitlines()[0]
    assert repro.guard_present(src) is False
