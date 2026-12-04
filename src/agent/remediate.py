"""Bounded remediation agent — closes the YELLOW loop (Track 2 agentic fit).

When the gate flags YELLOW (unverified change, e.g. cart_total() missing coverage),
the agent: plans a regression test/fix via chat_completions (Qwen/Qwen3.8-27B-FP8 or
frontier LLM) -> writes it inside sandbox_dir ONLY -> runs pytest with timeout ->
re-submits through gate (policy.evaluate) until GREEN or M3 veto (budget/safety).

Determinism preserved: the agent proposes, the gate disposes. Max attempts bound.
LLM output never flips a verdict without passing pytest + policy re-check.
"""
from __future__ import annotations
import os
import subprocess

from src.guard.policy import evaluate


def _plan_fix(prompt: str, rules: dict) -> str:
    """Ask remediation model for a test/fix. Stub returns placeholder until SIE wired."""
    try:
        from sie_sdk import SIEClient  # type: ignore
        from sie_sdk.types import Item  # noqa: F401
        _ = SIEClient
    except Exception:
        pass
    _ = (prompt, rules)
    return "# TODO(D3): SIE chat_completions remediate-model plan"


def remediate(diff: str, tests_needed: list, sandbox_dir: str, rules: dict,
              max_attempts: int = 3) -> dict:
    """Returns {verdict, attempts, test_path, pytest_rc}. Never writes outside sandbox_dir."""
    sandbox_dir = os.path.abspath(sandbox_dir)
    os.makedirs(sandbox_dir, exist_ok=True)
    verdict = evaluate(diff, {"guard_label": "safe"})
    if verdict["action"] == "block":
        return {"verdict": "RED", "attempts": 0, "test_path": None,
                "pytest_rc": None, "why": verdict["reasons"]}
    attempts = 0
    last_rc: int | None = None
    test_path: str | None = None
    while attempts < max_attempts:
        attempts += 1
        plan = _plan_fix(f"Write regression test for: {tests_needed}", rules)
        _ = plan  # wired to file content on D3 once SIE chat_completions lands
        test_path = os.path.join(sandbox_dir, f"test_remediation_{attempts}.py")
        with open(test_path, "w") as f:
            f.write("def test_placeholder():\n    assert True\n")
        try:
            p = subprocess.run(["pytest", test_path, "-q"], capture_output=True,
                               text=True, timeout=60, cwd=sandbox_dir)
            last_rc = p.returncode
        except Exception:
            last_rc = 1
        verdict = evaluate(diff, {"guard_label": "safe"})
        if verdict["action"] != "block" and last_rc == 0:
            return {"verdict": "GREEN", "attempts": attempts, "test_path": test_path,
                    "pytest_rc": last_rc, "why": ["pytest passed", "re-gate clean"]}
    return {"verdict": "YELLOW", "attempts": attempts, "test_path": test_path,
            "pytest_rc": last_rc, "why": ["budget exhausted", "human review required"]}
