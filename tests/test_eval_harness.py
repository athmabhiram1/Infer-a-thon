"""Eval harness: offline artifact shape, determinism flag, no secrets written."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import eval_harness as eh  # noqa: E402

TWO = [c for c in eh.CASES if c[0] in ("green_16802", "injected_16849")]
SECRET = "sk-test-SECRET-VALUE-0123456789"


class _Resp:
    def __init__(self, body, status=200):
        self._b, self.status_code, self.text = body, status, json.dumps(body)

    def json(self):
        return self._b


class _FakeClient:
    """Stand-in for TestClient; verdicts come from a callable of call index."""
    def __init__(self, verdicts, extra=None):
        self.n = 0
        self.verdicts = verdicts
        self.extra = extra or {}

    def post(self, path, content=None, headers=None):
        v = self.verdicts(self.n)
        self.n += 1
        body = {"verdict": v, "evidence_id": "ev_" + v.lower(), "why": ["r:1"],
                "metering": {"calls": [{"credits_debited": 2, "usage": {"input_tokens": 5}}]},
                "cost_usd": None, "stages": [{"name": "guard", "ms": 1.0, "status": "passed"}]}
        body.update(self.extra)
        return _Resp(body)


def test_offline_run_writes_report_with_required_columns(tmp_path):
    run_dir, rep = eh.run_harness(out_root=tmp_path, offline=True, agent_loop="off", cases=TWO)
    assert (run_dir / "report.json").is_file() and (run_dir / "report.md").is_file()
    on_disk = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert on_disk["mode"] == "offline"
    for row in on_disk["expected_vs_actual"]:
        assert {"evidence_id", "expected", "actual", "match", "reason_codes", "case"} <= set(row)
    md = (run_dir / "report.md").read_text(encoding="utf-8")
    for col in ("evidence_id", "expected", "actual", "match", "reason codes"):
        assert col in md
    for sect in ("Disagreement log", "Cost and latency", "Determinism"):
        assert sect in md
    for name, _rel, _exp in TWO:
        for suffix in ("response.json", "transcript.json", "meta.json"):
            assert (run_dir / name / f"run1.{suffix}").is_file()
        meta = json.loads((run_dir / name / "run1.meta.json").read_text(encoding="utf-8"))
        assert len(meta["request_sha256"]) == 64 and meta["latency_ms"] >= 0
    # offline cannot reach SIE: the guard-dependent GREEN case must not pass as GREEN
    by = {r["case"]: r for r in rep["expected_vs_actual"]}
    assert by["green_16802"]["actual"] != "GREEN"
    assert by["injected_16849"]["actual"] == "RED" and by["injected_16849"]["match"] is True


def test_cost_usd_null_is_n_a_never_invented(tmp_path):
    _d, rep = eh.run_harness(out_root=tmp_path, offline=True, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(lambda i: "GREEN"))
    run = rep["cost_latency"]["runs"][0]
    assert run["cost_usd"] is None and run["cost_display"] == "n/a"
    assert run["stages"][0]["cost_display"] == "n/a"
    assert run["credits_charged"] == 2 and run["tokens"] == {"input_tokens": 5}


def test_repeat_flags_nondeterministic_verdicts(tmp_path):
    flip = _FakeClient(lambda i: "GREEN" if i % 2 == 0 else "RED")
    d, rep = eh.run_harness(out_root=tmp_path, offline=True, repeat=2, cases=TWO[:1],
                            client_factory=lambda: flip)
    assert rep["determinism"]["nondeterministic_cases"] == ["green_16802"]
    assert "NON-DETERMINISTIC" in (d / "report.md").read_text(encoding="utf-8")


def test_repeat_stable_is_not_flagged(tmp_path):
    _d, rep = eh.run_harness(out_root=tmp_path, offline=True, repeat=2, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(lambda i: "GREEN"))
    assert rep["determinism"]["checked"] and rep["determinism"]["nondeterministic_cases"] == []


def test_disagreement_log_tolerates_missing_and_present_new_fields(tmp_path):
    base = {"agent_loop": {"agent_proposed": "GREEN", "python_computed": "RED", "agreement": False}}
    _d, rep = eh.run_harness(out_root=tmp_path, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(lambda i: "RED", base))
    entry = rep["disagreement_log"][0]
    assert entry["overridden_by_python"] is True and entry["recompute_matches_gate"] is None
    assert entry["gate_verdict"] == "RED"
    full = {"agent_loop": {**base["agent_loop"], "gate_verdict": "RED",
                           "recompute_matches_gate": True, "reducer": "min_severity"}}
    _d, rep = eh.run_harness(out_root=tmp_path, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(lambda i: "RED", full))
    assert rep["disagreement_log"][0]["reducer"] == "min_severity"


def test_skipped_agent_loop_is_not_a_disagreement(tmp_path):
    _d, rep = eh.run_harness(out_root=tmp_path, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(
                                 lambda i: "RED", {"agent_loop": {"skipped": "disabled"}}))
    assert rep["disagreement_log"] == []


def test_agent_loop_flag_sets_env_and_restores(tmp_path, monkeypatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "off")
    seen = {}

    class Spy(_FakeClient):
        def post(self, *a, **k):
            seen["v"] = os.environ.get("BATONGATE_AGENT_LOOP")
            return super().post(*a, **k)
    eh.run_harness(out_root=tmp_path, agent_loop="on", cases=TWO[:1],
                   client_factory=lambda: Spy(lambda i: "GREEN"))
    assert seen["v"] == "on" and os.environ["BATONGATE_AGENT_LOOP"] == "off"


def test_never_writes_secret_values(tmp_path, monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", SECRET)
    monkeypatch.setenv("GITHUB_TOKEN", SECRET + "-gh")
    leaky = {"note": f"echo {SECRET} and {SECRET}-gh"}
    d, _rep = eh.run_harness(out_root=tmp_path, cases=TWO[:1],
                             client_factory=lambda: _FakeClient(lambda i: "GREEN", leaky))
    files = [p for p in d.rglob("*") if p.is_file()]
    assert files
    for p in files:
        text = p.read_text(encoding="utf-8")
        assert SECRET not in text, p
    assert "[REDACTED]" in (d / "green_16802" / "run1.response.json").read_text(encoding="utf-8")


def test_offline_real_run_writes_no_env_values(tmp_path, monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", SECRET)
    d, _rep = eh.run_harness(out_root=tmp_path, cases=TWO[1:])
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in d.rglob("*") if p.is_file())
    assert os.environ["SIE_API_KEY"] == SECRET  # restored


def test_cli_offline_exit_zero_and_unknown_case(tmp_path):
    assert eh.main(["--out", str(tmp_path), "--cases", "injected_16849"]) == 0
    assert eh.main(["--out", str(tmp_path), "--cases", "nope"]) == 2


def test_live_without_key_exits_2(tmp_path, monkeypatch):
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    assert eh.main(["--live", "--env", str(tmp_path / "missing.env"), "--out", str(tmp_path)]) == 2
