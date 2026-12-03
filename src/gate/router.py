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


def route_query(query: str, intents: list[str]) -> RouteDecision:
    # TODO(D1-2): SIEClient encode BAAI/bge-m3 top-100 → score reranker top-10→top-3
    # → thresholds route_threshold/rerank_margin → allow|quarantine|abstain.
    # No SIE call in stub — keeps `make up` green before SIE wired.
    _ = (query, intents, assert_allowed, ALLOWED_MODELS)
    return RouteDecision(route="abstain", top_intent="", embed_score=0.0, rerank_score=0.0, margin=0.0)
