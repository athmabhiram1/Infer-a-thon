"""Schemas — interface of M1/M2. Tests cross this seam."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RouteDecision:
    route: str  # allow|quarantine|abstain
    top_intent: str = ""
    embed_score: float = 0.0
    rerank_score: float = 0.0
    margin: float = 0.0
    metering: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class FreezeDecision:
    action: str  # pass|redact_and_pass|freeze
    redacted_text: str = ""
    pii_spans: list = field(default_factory=list)
    guard_label: str = "error"  # safe|unsafe|error
    reasons: list = field(default_factory=list)
    metering: list[dict] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    elided: list[dict] = field(default_factory=list)  # lockfile files not sent to SIE
