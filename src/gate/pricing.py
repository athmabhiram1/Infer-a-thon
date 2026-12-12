"""List-price cost ESTIMATE for metered SIE calls. Never a billed amount.

Prices are the Serverless list prices Superlinked publishes on the model
catalog (``PRICING_SOURCE``, effective ``PRICING_AS_OF``). The estimate is
tokens x list price. It is secondary to ``credits_debited`` and ``cost_usd``,
which stay exactly what SIE reported. A call is *unpriced* (counted, never
treated as zero) when its model is missing or not in the table, or when SIE
reported no token usage for it.
"""
from __future__ import annotations
from collections.abc import Mapping

from .metering import is_valid_cost

PRICING_SOURCE = "https://superlinked.com/models"
PRICING_AS_OF = "2026-12-03"
PRICING_BASIS = "list_price_equivalent"

# model id -> (USD per 1M input tokens, USD per 1M output tokens or None).
# ``None`` means one flat per-token price: output tokens are not billed apart.
LIST_PRICES_USD_PER_1M: dict[str, tuple[float, float | None]] = {
    "BAAI/bge-m3": (0.0377, None),  # dense Search/encode price
    "Qwen/Qwen3-Reranker-4B": (0.0425, None),
    "Qwen/Qwen3-Reranker-0.6B": (0.017, None),
    "fastino/gliner2-large-v1": (0.186, None),
    "Qwen/Qwen3Guard-Gen-4B": (0.05, 0.75),
    "knowledgator/gliclass-instruct-large-v1.0": (0.19, None),
    "fastino/GLiNER2.5-Decide": (0.28, None),
    "Qwen/Qwen3.5-4B": (0.305, 1.53),
    "Qwen/Qwen3.8-27B-FP8": (0.25, 2.75),
}


def _tokens(usage: object, *keys: str) -> float | None:
    if not isinstance(usage, Mapping):
        return None
    for key in keys:
        if is_valid_cost(usage.get(key)):
            return float(usage[key])
    return None


def estimate_call_usd(call: object) -> float | None:
    """Return the list-price estimate for one metering call, or ``None`` if unpriced."""
    if not isinstance(call, Mapping):
        return None
    model = call.get("model")
    prices = LIST_PRICES_USD_PER_1M.get(model) if isinstance(model, str) else None
    if prices is None:
        return None
    usage = call.get("usage")
    tokens_in = _tokens(usage, "input_tokens", "prompt_tokens")
    if tokens_in is None:
        return None
    usd = tokens_in * prices[0] / 1_000_000
    if prices[1] is not None:
        tokens_out = _tokens(usage, "output_tokens", "completion_tokens")
        if tokens_out is None:
            return None
        usd += tokens_out * prices[1] / 1_000_000
    return usd


def estimate_cost(metering: object) -> dict | None:
    """Return a labelled list-price estimate for a metering receipt, or ``None``.

    ``usd`` sums only the priced calls and is ``None`` when none were priced;
    ``unpriced_calls`` says how many calls it leaves out.
    """
    if not isinstance(metering, Mapping):
        return None
    calls = metering.get("calls")
    if not isinstance(calls, list):
        calls = [metering]
    if not calls:
        return None
    amounts = [estimate_call_usd(call) for call in calls]
    priced = [amount for amount in amounts if amount is not None]
    return {
        "usd": round(sum(priced), 8) if priced else None,
        "basis": PRICING_BASIS,
        "source": PRICING_SOURCE,
        "as_of": PRICING_AS_OF,
        "priced_calls": len(priced),
        "unpriced_calls": len(amounts) - len(priced),
    }
