"""Per-call model/role attribution, list-price estimate, and evidence-id stability. Offline."""
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, ".")
from scripts import verify_metering  # noqa: E402
from src.agent import llm as agent_llm  # noqa: E402
from src.gate import decide as decide_mod  # noqa: E402
from src.gate import narrate as narrate_mod  # noqa: E402
from src.gate.metering import (  # noqa: E402
    METERING_ROLES,
    request_metadata,
    sanitize_metering,
    sanitize_metering_call,
)
import src.api.main as api  # noqa: E402
import src.gate.router as router  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GUARD = "Qwen/Qwen3Guard-Gen-4B"
CLEAN_ID, RISKY_ID = "ev_119d3385b4a5", "ev_aaa44a46000c"


def _read(name: str) -> str:
    return (ROOT / "fixtures" / "prs" / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _offline_rerank(monkeypatch):
    monkeypatch.setattr(
        router, "rerank_hint",
        lambda q, c, rules: {**router.exemplar_hint(q, list(c), path="NUL"), "metering": []})


def test_code_supplied_model_and_role_replace_provider_values():
    response = {"request": {"served_by": "local", "model": "evil/model", "role": "<script>"}}
    call = request_metadata(response, model=GUARD, role="guard_qwen")
    assert call == {"served_by": "local", "model": GUARD, "role": "guard_qwen"}


def test_provider_model_and_role_are_not_trusted_without_code_attribution():
    response = {"request": {"served_by": "local", "model": GUARD, "role": "guard_qwen"}}
    assert request_metadata(response) == {"served_by": "local"}


def test_already_attributed_receipt_keeps_its_validated_attribution():
    response = {"request": {"served_by": "local", "model": GUARD, "role": "guard_qwen"}}
    assert request_metadata(response, attributed=True) == {
        "served_by": "local", "model": GUARD, "role": "guard_qwen"}


def test_unlisted_model_or_role_from_code_is_dropped():
    response = {"request": {"served_by": "local"}}
    assert request_metadata(response, model="evil/model", role="x" * 5000) == {"served_by": "local"}


def test_every_call_of_a_receipt_is_attributed():
    response = {"request": {"calls": [{"served_by": "local"}, {"served_by": "local"}]}}
    receipt = request_metadata(response, model=GUARD, role="guard_qwen")
    assert [c["model"] for c in receipt["calls"]] == [GUARD, GUARD]


def test_sanitizer_validates_model_and_role_but_old_rows_still_pass():
    assert sanitize_metering_call({"served_by": "local"}) == {"served_by": "local"}
    kept = sanitize_metering_call({"served_by": "local", "model": GUARD, "role": "embed"})
    assert kept == {"served_by": "local", "model": GUARD, "role": "embed"}
    bad = sanitize_metering_call({"served_by": "local", "model": "evil/model", "role": ["x"]})
    assert bad == {"served_by": "local"}
    assert sanitize_metering({"calls": [{"served_by": "local", "role": "nope"}]}) == {
        "calls": [{"served_by": "local"}]}


def test_roles_cover_every_call_site():
    assert METERING_ROLES == {
        "embed", "rerank", "pii_ner", "guard_qwen", "decide", "narrate", "remediate"}


def test_narrate_decide_and_remediate_calls_carry_model_and_role():
    request = {"served_by": "local", "usage": {"input_tokens": 5}}

    class NarrateClient:
        def chat_completions(self, model, messages, **kwargs):
            return {"choices": [{"message": {"content": "ok"}}], "request": request}

    out = narrate_mod.narrate("RED", [], {}, client=NarrateClient(),
                              rules={"models": {"narrate": "Qwen/Qwen3.5-4B"}})
    assert out["metering"]["model"] == "Qwen/Qwen3.5-4B"
    assert out["metering"]["role"] == "narrate"

    body = {"answers": [{"type": "choice", "name": "merge_readiness", "choice": "block",
                         "confidence": 0.8, "probabilities": [
                             {"value": "merge_ready", "probability": 0.1},
                             {"value": "needs_review", "probability": 0.1},
                             {"value": "block", "probability": 0.8}]}],
            "request": request}
    http = httpx.Client(base_url="http://sie.test",
                        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body)))
    decided = decide_mod.decide_merge_ready(
        {"verdict": "block", "route": "main", "reasons": [], "file_count": 1}, client=http,
        rules={"models": {"decide": "fastino/GLiNER2.5-Decide"}, "demo": {"provision_timeout_s": 5}})
    assert decided["metering"]["model"] == "fastino/GLiNER2.5-Decide"
    assert decided["metering"]["role"] == "decide"

    class RemediateClient:
        def chat_completions(self, model, messages, **kwargs):
            return {"choices": [{"message": {"content": "x = 1"}}], "request": request}

    reply = agent_llm.complete("hi", {"models": {"remediate": "Qwen/Qwen3.8-27B-FP8"}},
                               client=RemediateClient())
    assert reply["metering"]["model"] == "Qwen/Qwen3.8-27B-FP8"
    assert reply["metering"]["role"] == "remediate"


def test_verify_metering_accepts_old_and_new_rows_and_rejects_malformed_attribution():
    def row(metering):
        return {"served_by": "local", "cost_usd": None, "latency_ms": 5, "metering": metering}

    assert verify_metering.check_entry(row({"calls": [{"served_by": "local"}]})) is None
    assert verify_metering.check_entry(row(
        {"calls": [{"served_by": "local", "model": GUARD, "role": "guard_qwen"}]})) is None
    assert verify_metering.check_entry(row({"calls": [{"role": 7}]})) is not None


def _guard_with_receipt(_text):
    return {"label": "safe", "raw": {}, "metering": [
        {"served_by": "local", "credits_debited": 2, "model": GUARD, "role": "guard_qwen",
         "usage": {"input_tokens": 1000, "output_tokens": 10}}]}


def _verdict(diff, guard_fn):
    return api.build_verdict(diff, guard_fn=guard_fn, remediate_fn=None)


@pytest.mark.parametrize("name, expected_id, expected_verdict", [
    ("fastapi-16802-clean.diff", CLEAN_ID, "GREEN"),
    ("fastapi-11560-risky.diff", RISKY_ID, "RED"),
])
def test_evidence_id_is_unchanged_by_attribution_and_estimate(name, expected_id, expected_verdict):
    """The id hashes only verdict+diff, so new metering fields cannot move it.

    Offline this uses the guard test seam (no SIE call); the ids are the ones
    the live run of the same fixtures produced before this change.
    """
    diff = _read(name)
    bare = _verdict(diff, lambda _t: {"label": "safe", "raw": {}})
    metered = _verdict(diff, _guard_with_receipt)
    assert bare["verdict"] == metered["verdict"] == expected_verdict
    assert bare["evidence_id"] == metered["evidence_id"] == expected_id


def test_gate_result_carries_attributed_calls_and_a_labelled_estimate_not_a_bill():
    result = _verdict(_read("fastapi-16802-clean.diff"), _guard_with_receipt)
    assert result["cost_usd"] is None
    assert result["metering"]["calls"][0]["role"] == "guard_qwen"
    estimate = result["cost_estimate"]
    assert estimate["basis"] == "list_price_equivalent"
    assert estimate["source"].startswith("https://")
    assert estimate["usd"] == pytest.approx(1000 * 0.05 / 1e6 + 10 * 0.75 / 1e6)
    assert estimate["unpriced_calls"] == 0
    assert json.dumps(result)


def test_result_without_metering_has_no_estimate():
    result = _verdict(_read("fastapi-16802-clean.diff"), lambda _t: {"label": "safe", "raw": {}})
    assert result["metering"] is None and result["cost_estimate"] is None
