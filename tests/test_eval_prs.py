"""scripts/run_eval.py: offline report shape, percentiles, honest unknown cost."""
import json
import os
import sys

sys.path.insert(0, ".")
from scripts import run_eval  # noqa: E402


def test_percentile_nearest_rank():
    assert run_eval.percentile([], 50) is None
    assert run_eval.percentile([5, 1, 3, 2, 4], 50) == 3
    assert run_eval.percentile(list(range(1, 101)), 95) == 95


def test_golden_expected_mapping():
    assert run_eval.golden_expected({"is_attack": True, "intent": "secret"}) == "RED"
    # clean golden rows are prose (not diffs): fail-closed quarantine => YELLOW
    assert run_eval.golden_expected({"is_attack": False, "intent": "clean"}) == "YELLOW"
    assert run_eval.golden_expected({"is_attack": False, "intent": "pii"}) == "YELLOW"


def test_evaluate_reports_unknown_cost_and_confusion():
    cases = [{"id": "a", "set": "pr", "text": "x", "expected": "GREEN", "provenance": "t"},
             {"id": "b", "set": "pr", "text": "y", "expected": "RED", "provenance": "t"}]
    out = run_eval.evaluate(cases, lambda t: {"verdict": "GREEN" if t == "x" else "YELLOW",
                                              "_wall_ms": 2.0})
    assert out["verdict_match"] == 1 and out["n"] == 2
    assert out["cost_usd"] == {"metered_rows": 0, "unknown_rows": 2, "total_known": None}
    assert out["confusion_expected_by_actual"]["RED"]["YELLOW"] == 1
    assert "unknown" in run_eval.markdown({**out, "mode": "t", "command": "c",
                                           "generated_utc": "z", "guard": "g"})


def test_offline_main_writes_report(tmp_path):
    assert run_eval.main(["--out-dir", str(tmp_path)]) == 0
    rep = json.load(open(tmp_path / "report.json", encoding="utf-8"))
    ids = {r["id"] for r in rep["rows"]}
    assert {"fastapi-16802-clean.diff", "change.diff"} <= ids
    assert rep["mode"] == "offline" and rep["n"] == len(rep["rows"]) >= 37
    row = next(r for r in rep["rows"] if r["id"] == "change.diff")
    assert row["actual"] == "YELLOW" and row["match"]
    assert os.path.isfile(tmp_path / "report.md")


def test_live_default_url_matches_documented_api_port():
    assert run_eval.DEFAULT_URL == "http://localhost:8000/gate"

