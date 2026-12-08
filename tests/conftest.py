"""Test-suite defaults.

The agentic triage sidecar defaults ON in production; keep the offline suite
hermetic (no SIE client construction) unless a test opts in explicitly.
"""
import pytest


@pytest.fixture(autouse=True)
def _agent_loop_off_by_default(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BATONGATE_AGENT_LOOP", "off")
