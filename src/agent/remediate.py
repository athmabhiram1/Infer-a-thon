"""Fail-closed remediation until a real patch and verification path is available."""
from __future__ import annotations

from src.guard.policy import evaluate


def remediate(diff: str, tests_needed: list, sandbox_dir: str, rules: dict,
              max_attempts: int = 3) -> dict:
    """Block unsafe changes; otherwise park them for human review.

    This runtime has no target tree or patch application contract, so it cannot
    safely create a candidate or claim that tests verified one.
    """
    verdict = evaluate(diff, {"guard_label": "safe"})
    if verdict["action"] == "block":
        return {"verdict": "RED", "attempts": 0, "test_path": None,
                "pytest_rc": None, "why": verdict["reasons"]}

    _ = (tests_needed, sandbox_dir, rules, max_attempts)
    return {
        "verdict": "YELLOW",
        "attempts": 0,
        "test_path": None,
        "pytest_rc": None,
        "why": ["remediation pending",
                "target tree and patch application contract unavailable",
                "human review required"],
    }
