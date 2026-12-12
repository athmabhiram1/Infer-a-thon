"""Paraphrase evidence for the leak scanner: what the embedding adds over string matching.

``evals/leak/paraphrase_cases.jsonl`` holds reworded copies of corpus entries
(string matching finds nothing, bge-m3 cosine is above the leak threshold) and
one unrelated control (cosine below the threshold). The offline tests check the
recorded measurements; the live test re-measures them against real SIE and only
runs with ``BATONGATE_LIVE_SIE=1`` and a configured SIE key.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import yaml

from src.freezer import leak
from src.gate.diffparse import looks_like_diff, parse_diff

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "evals" / "leak" / "paraphrase_cases.jsonl"
CASES = [json.loads(line) for line in CASES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
EVAL = leak.load_eval_set(str(ROOT / "evals" / "leak" / "eval_set.jsonl"))
RULES = yaml.safe_load((ROOT / "rules.yaml").read_text(encoding="utf-8"))
THRESHOLD = float(RULES["thresholds"]["leak_cosine"])
PARAPHRASES = [c for c in CASES if c["kind"] == "paraphrase"]
CONTROLS = [c for c in CASES if c["kind"] == "negative_control"]
CASE_IDS = [c["id"] for c in CASES]
MEASURED_KEYS = {"cosine", "threshold", "model", "verdict", "date"}


def test_file_has_two_paraphrases_and_one_control():
    assert len(PARAPHRASES) == 2 and len(CONTROLS) == 1
    assert len(set(CASE_IDS)) == len(CASE_IDS)


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_case_schema(case):
    assert case["kind"] in {"paraphrase", "negative_control"}
    assert isinstance(case["diff"], str) and case["diff"]
    assert MEASURED_KEYS <= set(case["measured"])
    corpus_ids = {str(item["id"]) for item in EVAL}
    if case["kind"] == "paraphrase":
        assert case["source_id"] in corpus_ids
    else:
        assert case["source_id"] is None


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_diff_parses_as_unified_diff(case):
    assert looks_like_diff(case["diff"])
    parsed = parse_diff(case["diff"])
    assert not parsed.errors
    assert len(parsed.files) == 1
    assert any(line.startswith("+") and not line.startswith("+++") for line in case["diff"].splitlines())


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_string_matching_finds_nothing(case):
    assert leak.verbatim_hits(case["diff"], EVAL) == []


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_recorded_measurement_matches_current_config(case):
    m = case["measured"]
    assert m["threshold"] == THRESHOLD
    assert m["model"] == RULES["models"]["embed"]
    expected = "contaminated" if m["cosine"] > THRESHOLD else "clean"
    assert m["verdict"] == expected


def test_recorded_paraphrases_score_above_threshold_and_control_below():
    for case in PARAPHRASES:
        assert case["measured"]["cosine"] > THRESHOLD, case["id"]
    for case in CONTROLS:
        assert case["measured"]["cosine"] < THRESHOLD, case["id"]
    assert min(c["measured"]["cosine"] for c in PARAPHRASES) > max(c["measured"]["cosine"] for c in CONTROLS)


def _live_client():
    if os.environ.get("BATONGATE_LIVE_SIE") != "1":
        pytest.skip("set BATONGATE_LIVE_SIE=1 (and SIE_API_KEY or SIE_BASE_URL) to run live SIE tests")
    if not (os.environ.get("SIE_API_KEY") or os.environ.get("SIE_BASE_URL")):
        pytest.skip("no SIE_API_KEY or SIE_BASE_URL configured")
    pytest.importorskip("sie_sdk")
    from src.gate.sie_client import make_client

    return make_client("embed")


def test_live_embedding_catches_paraphrases_that_string_matching_misses():
    client = _live_client()
    scores = {}
    for case in CASES:
        result = leak.leak_scan(case["diff"], EVAL, client=client, rules=RULES)
        assert result.get("reason") != "leak_scan_error", result
        scores[case["id"]] = result
    for case in PARAPHRASES:
        assert scores[case["id"]]["verdict"] == "contaminated", scores[case["id"]]
        assert scores[case["id"]]["leak_score"] > THRESHOLD
    for case in CONTROLS:
        assert scores[case["id"]]["verdict"] == "clean", scores[case["id"]]
        assert scores[case["id"]]["leak_score"] < THRESHOLD
