import os
import sys

sys.path.insert(0, "src")
from agent.remediate import remediate  # noqa: E402


def test_block_stays_blocked(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    out = remediate("AKIAIOSFODNN7EXAMPLE leak", ["test_x"], str(tmp_path / "box"), rules)
    assert out["verdict"] == "RED" and out["attempts"] == 0


def test_yellow_fixes_to_green_in_sandbox(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    box = str(tmp_path / "box")
    out = remediate("rename currency_symbol", ["test_format.py"], box, rules, max_attempts=2)
    assert out["verdict"] == "GREEN" and out["pytest_rc"] == 0
    assert os.path.realpath(out["test_path"]).startswith(os.path.realpath(box))


def test_loop_is_bounded(tmp_path):
    rules = {"models": {}, "thresholds": {}}
    out = remediate("change", ["t"], str(tmp_path / "b"), rules, max_attempts=1)
    assert out["attempts"] <= 1
