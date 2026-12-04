import os
import sys

sys.path.insert(0, "src")
from agent.remediate import remediate  # noqa: E402


def test_block_stays_blocked(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    out = remediate("AKIAIOSFODNN7EXAMPLE leak", ["test_x"], str(tmp_path / "box"), rules)
    assert out["verdict"] == "RED" and out["attempts"] == 0


def test_unverifiable_remediation_stays_yellow_without_placeholder_test(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    box = str(tmp_path / "box")
    out = remediate("rename currency_symbol", ["test_format.py"], box, rules, max_attempts=2)
    assert out["verdict"] == "YELLOW"
    assert out["pytest_rc"] is None
    assert out["test_path"] is None
    assert "remediation pending" in out["why"]
    assert list(tmp_path.rglob("test_placeholder.py")) == []


def test_loop_is_bounded(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    out = remediate("change", ["t"], str(tmp_path / "b"), rules, max_attempts=1)
    assert out["attempts"] <= 1
