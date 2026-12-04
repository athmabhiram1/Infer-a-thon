"""Focused contract checks for the portable Lane 3 demo shell runner."""
from pathlib import Path


RUNNER = Path(__file__).resolve().parents[1] / "demo" / "90sec.sh"


def test_runner_labels_injected_payloads_and_validates_api_responses():
    source = RUNNER.read_text(encoding="utf-8")

    assert "SYNTHETIC / INJECTED replay payload" in source
    assert '"verdict"' in source
    assert "curl --fail-with-body" in source
    assert "API returned" in source


def test_runner_has_an_honest_non_success_path_when_live_api_is_unavailable():
    source = RUNNER.read_text(encoding="utf-8")

    assert "Live API unavailable" in source
    assert "exit 2" in source
    assert "Same hashes, same verdicts" not in source
