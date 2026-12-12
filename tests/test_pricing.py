"""List-price estimate: math, unpriced accounting, and the eval report fields. Offline."""
import sys

import pytest

sys.path.insert(0, ".")
from scripts import run_eval  # noqa: E402
from src.gate.model_registry import ALLOWED_MODELS  # noqa: E402
from src.gate.pricing import (  # noqa: E402
    LIST_PRICES_USD_PER_1M,
    estimate_call_usd,
    estimate_cost,
)


def test_every_allow_listed_model_has_a_published_price():
    assert set(ALLOWED_MODELS.values()) <= set(LIST_PRICES_USD_PER_1M)


def test_flat_priced_model_uses_input_tokens_only():
    call = {"model": "BAAI/bge-m3", "usage": {"input_tokens": 2_000_000, "output_tokens": 9}}
    assert estimate_call_usd(call) == pytest.approx(2 * 0.0377)


def test_chat_model_prices_input_and_output_separately():
    call = {"model": "Qwen/Qwen3.8-27B-FP8",
            "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}}
    assert estimate_call_usd(call) == pytest.approx(0.25 + 2.75)


@pytest.mark.parametrize("call", [
    {"usage": {"input_tokens": 10}},
    {"model": "unknown/model", "usage": {"input_tokens": 10}},
    {"model": "BAAI/bge-m3"},
    {"model": "BAAI/bge-m3", "usage": {"credits_charged": 3}},
    {"model": "Qwen/Qwen3Guard-Gen-4B", "usage": {"input_tokens": 10}},
    "not-a-call",
])
def test_unpriceable_calls_return_none_never_zero(call):
    assert estimate_call_usd(call) is None


def test_estimate_counts_unpriced_calls_and_leaves_them_out_of_the_total():
    receipt = {"calls": [
        {"model": "BAAI/bge-m3", "usage": {"input_tokens": 1_000_000}},
        {"served_by": "local"},
    ]}
    assert estimate_cost(receipt) == {
        "usd": pytest.approx(0.0377), "basis": "list_price_equivalent",
        "source": "https://superlinked.com/models", "as_of": "2026-12-03",
        "priced_calls": 1, "unpriced_calls": 1}


def test_estimate_usd_is_null_when_nothing_could_be_priced():
    assert estimate_cost({"calls": [{"served_by": "local"}]})["usd"] is None
    assert estimate_cost(None) is None
    assert estimate_cost({"calls": []}) is None


def test_single_call_receipt_is_estimated():
    receipt = {"model": "Qwen/Qwen3-Reranker-4B", "usage": {"input_tokens": 1_000_000}}
    assert estimate_cost(receipt)["usd"] == pytest.approx(0.0425)


def test_eval_report_keeps_billed_cost_null_and_adds_labelled_estimate():
    cases = [{"id": "a", "set": "pr", "text": "x", "expected": "GREEN", "provenance": "t"},
             {"id": "b", "set": "pr", "text": "y", "expected": "GREEN", "provenance": "t"}]
    estimates = {
        "x": {"usd": 0.001, "unpriced_calls": 1},
        "y": None,
    }
    out = run_eval.evaluate(cases, lambda t: {
        "verdict": "GREEN", "_wall_ms": 1.0, "cost_usd": None, "cost_estimate": estimates[t]})
    assert out["cost_usd"] == {"metered_rows": 0, "unknown_rows": 2, "total_known": None}
    assert out["cost_estimate_usd"] == {
        "basis": "list_price_equivalent", "source": "https://superlinked.com/models",
        "as_of": "2026-12-03", "rows_estimated": 1, "unpriced_calls": 1, "total": 0.001}
    assert [r["cost_estimate_usd"] for r in out["rows"]] == [0.001, None]
    md = run_eval.markdown({**out, "mode": "t", "command": "c", "generated_utc": "z", "guard": "g"})
    assert "list_price_equivalent, not billed" in md
