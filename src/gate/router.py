"""M1 router — staged #1044. SIE encode→rerank→extract, Python decides.

Prod path uses SIEClient only. See BUILD_RULES §2. Thresholds from rules.yaml.
"""
from __future__ import annotations
import yaml
from .schemas import RouteDecision
from .model_registry import assert_allowed, ALLOWED_MODELS


def load_thresholds(path: str = "rules.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def route_query(query: str, intents: list[str], model_embed: str | None = None,
                model_rerank: str | None = None) -> RouteDecision:
    # TODO(D1-2): resolve defaults from load_thresholds()["models"] + assert_allowed,
    # encode top-100 via embed model → score reranker top-10→top-3 (IDs from rules.yaml)
    # → thresholds route_threshold/rerank_margin → allow|quarantine|abstain.
    # No SIE call in stub — keeps `make up` green before SIE wired.
    # NOTE: no literal model ID or threshold here — BUILD_RULES §3.
    _ = (query, intents, model_embed, model_rerank, assert_allowed, ALLOWED_MODELS)
    return RouteDecision(route="abstain", top_intent="", embed_score=0.0, rerank_score=0.0, margin=0.0)
