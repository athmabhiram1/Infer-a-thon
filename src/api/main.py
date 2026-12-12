"""BatonGate API — FastAPI. SIE senses, deterministic Python decides. Fail-closed."""
from collections import OrderedDict, deque
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
import secrets
import threading
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, model_validator

from src.guard.policy import deterministic_veto
from src.gate.metering import (
    is_valid_cost,
    MAX_METERING_CALLS,
    request_metadata,
    sanitize_metering,
    sanitize_metering_call,
)
from src.gate import pipeline_extras as extras
from src.gate import comment_log
from src.gate.pricing import estimate_cost
from src.sre.api import router as sre_router
from src.api.read_routes import router as read_router
from src.api.verify_routes import router as verify_router
from src.api import github_pr
from src.api.github_pr import GitHubPRError
from src.api.body_cap import BodyCapMiddleware
from src.api.readiness import (
    DEFAULT_PREWARM_RECEIPT_PATH,
    PrewarmStatus,
    load_prewarm_models,
    read_prewarm_status,
)

try:
    from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST  # type: ignore
    _METRICS = True
    _ROUTES = Counter("batongate_routes_total", "Gate verdicts", ["verdict"])
    _LAT = Histogram("batongate_latency_ms", "Gate latency ms")
    _COST = Histogram("batongate_cost_usd", "Cost per verdict")
except Exception:
    _METRICS = False

app = FastAPI(title="BatonGate")


def _printable(value):
    """Make a validation-error structure safe to serialise as UTF-8 JSON.

    Echoed client input can hold lone surrogates (a JSON U+D800 escape is
    accepted by the parser but cannot be encoded as UTF-8); echoing one would
    turn a 422 into a 500.
    """
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, dict):
        return {_printable(k): _printable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_printable(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    try:
        detail = _printable(jsonable_encoder(exc.errors()))
    except Exception:
        detail = [{"type": "value_error", "msg": "invalid request"}]
    return JSONResponse(status_code=422, content={"detail": detail})

app.include_router(sre_router)
app.include_router(read_router)
app.include_router(verify_router)
app.include_router(github_pr.router)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CORS = "http://localhost:3000,http://127.0.0.1:3000"
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("BATONGATE_CORS_ORIGINS", _DEFAULT_CORS).split(",")
    if origin.strip() and origin.strip() != "*"
]
app.add_middleware(BodyCapMiddleware)  # inside CORS so 413s carry CORS headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Approver-ID", "X-Approver-Token", "X-Approval-Token"],
    expose_headers=["X-BatonGate-Route"],
)


class GateRequest(BaseModel):
    repo_url: str | None = Field(default=None, min_length=1)
    diff: str | None = Field(default=None, min_length=1)
    pr_url: str | None = Field(default=None, min_length=1, max_length=5000)
    budget_cents: int = Field(default=20, ge=0)

    @model_validator(mode="after")
    def has_gate_input(self) -> "GateRequest":
        if self.diff and self.pr_url:
            raise ValueError("provide exactly one of diff or pr_url, not both")
        if self.pr_url:
            return self
        if not self.diff and self.repo_url:
            raise ValueError("repo_url-only requests are unsupported; provide a diff")
        if not self.diff:
            raise ValueError("diff is required")
        return self


class GateVerdict(BaseModel):
    verdict: str = Field(pattern="^(GREEN|YELLOW|RED)$")
    why: list[str] = []
    tests_to_run: list[str] = []
    owner_to_tag: str = ""
    evidence_id: str = ""
    served_by: str | None = None
    cost_usd: float | None = None
    cost_estimate: dict | None = None
    metering: dict | None = None
    latency_ms: int = 0
    summary: str | None = None
    advisory: dict | None = None
    remediation: dict | None = None
    stages: list[dict] | None = None
    source: dict | None = None
    agent_loop: dict | None = None
    would_post: str | None = None
    cache: dict | None = None


class RecheckRequest(BaseModel):
    diff: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1, max_length=64)
    budget_cents: int = Field(default=20, ge=0)


# ---------------------------------------------------------------------------
# Pure helpers — no SIE, no I/O. Tested directly by tests/test_api.py
# (no TestClient / httpx needed).
# ---------------------------------------------------------------------------

ACTION_TO_VERDICT = {"allow": "GREEN", "redact": "YELLOW", "block": "RED"}


def map_verdict(action: str) -> str:
    """Policy action -> verdict color. Unknown action => RED (fail-closed)."""
    return ACTION_TO_VERDICT.get(action, "RED")


def make_evidence_id(diff: str, verdict: str) -> str:
    """Deterministic evidence id: 'ev_' + 12 hex chars of sha256(verdict:diff)."""
    import hashlib
    digest = hashlib.sha256(f"{verdict}:{diff}".encode()).hexdigest()[:12]
    return f"ev_{digest}"


def request_metering(result: dict | None) -> dict | None:
    """Return safe provider metering, or ``None`` when absent/malformed."""
    return request_metadata(result, attributed=True)


def served_by_from_request(result: dict | None) -> str | None:
    """Stamp served_by from SIE result["request"]. Absent/unknown => None.

    Never fabricate or normalize billing/routing terms.
    """
    try:
        req = request_metering(result) or {}
        served = req.get("served_by")
    except Exception:
        return None
    if isinstance(served, str) and served:
        return served
    calls = req.get("calls")
    if isinstance(calls, list) and calls:
        values = [call.get("served_by") for call in calls if isinstance(call, dict)]
        if len(values) == len(calls) and all(isinstance(value, str) and value for value in values):
            return values[0] if len(set(values)) == 1 else None
    return None


def _known_costs(result: dict | None) -> list[float] | None:
    """Read complete, validated USD values from one metering receipt."""
    try:
        req = request_metering(result) or {}
        calls = req.get("calls")
        if isinstance(calls, list):
            costs = [call.get("cost_usd") for call in calls if isinstance(call, dict)]
            if not costs or len(costs) != len(calls) or any(not is_valid_cost(cost) for cost in costs):
                return None
            return [float(cost) for cost in costs]
        if req.get("cost_usd") is not None:
            if not is_valid_cost(req["cost_usd"]):
                return None
            return [float(req["cost_usd"])]
    except Exception:
        return None
    return None


def cost_from_request(result: dict | None) -> float | None:
    """Read an explicit representable USD total; never relabel credits as dollars."""
    costs = _known_costs(result)
    if costs is None:
        return None
    total = 0.0
    for cost in costs:
        total += cost
        if not math.isfinite(total):
            return None
    return total


def cost_exceeds_budget(result: dict | None, budget_cents: int) -> bool:
    """Compare known USD costs without requiring their float sum to be representable."""
    costs = _known_costs(result)
    if costs is None:
        return False
    return _costs_exceed_budget(costs, budget_cents)


def _costs_exceed_budget(costs: list[float], budget_cents: int) -> bool:
    """Compare a complete sequence of validated USD costs with the budget."""
    try:
        budget = Decimal(int(budget_cents)) / Decimal(100)
    except (ArithmeticError, TypeError, ValueError):
        return False
    total = Decimal(0)
    try:
        for cost in costs:
            total += Decimal(str(cost))
            if total > budget:
                return True
    except (InvalidOperation, ValueError):
        return False
    return False


def _raw_request_calls(result: object) -> list[object] | None:
    """Read provider calls before display-size limits discard their cost evidence."""
    if not isinstance(result, Mapping):
        return None
    request = result.get("request")
    if not isinstance(request, Mapping):
        return None
    calls = request.get("calls")
    if isinstance(calls, list):
        return list(calls)
    if calls is not None:
        return None
    return [request]


def _complete_call_costs(calls: list[object]) -> list[float] | None:
    """Return USD costs only when every observed call reports a valid amount."""
    costs: list[float] = []
    for call in calls:
        if not isinstance(call, Mapping):
            return None
        cost = call.get("cost_usd")
        if not is_valid_cost(cost):
            return None
        costs.append(float(cost))
    return costs


def _sum_costs(costs: list[float]) -> float | None:
    """Sum finite provider costs without converting unknown cost into zero."""
    total = 0.0
    for cost in costs:
        total += cost
        if not math.isfinite(total):
            return None
    return total


def merge_metering(primary: dict | None, additional_calls: list[dict] | None) -> dict | None:
    """Add observed provider calls without changing a single-call receipt shape."""
    additions = [
        call for raw_call in additional_calls or []
        if (call := sanitize_metering_call(raw_call)) is not None
    ]
    if not additions:
        return dict(primary) if isinstance(primary, dict) else None
    if not isinstance(primary, dict):
        return {"calls": additions}
    existing_calls = primary.get("calls")
    if isinstance(existing_calls, list):
        calls = [
            call for raw_call in existing_calls
            if (call := sanitize_metering_call(raw_call)) is not None
        ]
    else:
        calls = [dict(primary)]
    return sanitize_metering({"calls": [*calls, *additions]})


_RECENT: deque = deque(maxlen=20)


def record_recent(entry: dict) -> dict:
    """Append one row to the in-memory ring buffer (last 20 kept)."""
    row = {
        "id": entry.get("id", ""),
        "verdict": entry.get("verdict", ""),
        "why": entry.get("why", []),
        "served_by": entry.get("served_by"),
        "cost": entry.get("cost"),
        "metering": entry.get("metering"),
        "latency": entry.get("latency", 0),
    }
    # Optional keys only when present, so the original 7-key row is unchanged.
    for key in ("summary", "advisory", "source"):
        if entry.get(key) is not None:
            row[key] = entry[key]
    _RECENT.append(row)
    return row


def get_recent() -> list:
    return list(_RECENT)


def clear_recent() -> None:
    _RECENT.clear()


def _remediate_in_sandbox(fn, diff: str, tests_needed: list):
    import tempfile
    try:
        from src.gate.router import load_thresholds  # type: ignore
        rules = load_thresholds()
    except Exception:
        rules = {}
    with tempfile.TemporaryDirectory(prefix="gate_remediate_") as sandbox:
        return fn(diff, tests_needed, sandbox, rules)


def _maybe_remediate(diff: str, tests_needed: list, remediate_fn) -> dict | None:
    """Run the YELLOW remediation agent and return a PROPOSAL (never a verdict).

    remediate_fn: "auto" (lazy-import src.agent.remediate), a callable, or None
    (skip, used by hermetic tests). Bounded by ``extras.REMEDIATE_TIMEOUT_S`` on
    a worker thread; timeout/error => an ``unavailable`` proposal. Never raises.
    """
    if remediate_fn is None:
        return None
    try:
        if remediate_fn == "auto":
            from src.agent.remediate import remediate as fn  # type: ignore
        else:
            fn = remediate_fn
        ok, raw = extras.call_with_timeout(
            _remediate_in_sandbox, extras.REMEDIATE_TIMEOUT_S, fn, diff, tests_needed)
        if not ok:
            return extras.unavailable_proposal("remediation timed out or failed")
        return extras.public_proposal(raw, diff)
    except Exception:
        return extras.unavailable_proposal("remediation unavailable")


def sie_leak(text: str) -> dict:
    """Production leak scan (M2). Tests inject ``leak_fn`` or patch this name."""
    return extras.default_leak(text)


def sie_narrate(verdict: str, reasons: list, context: dict) -> dict:
    return extras.default_narrate(verdict, reasons, context)


def sie_decide(summary: dict) -> dict:
    return extras.default_decide(summary)


def agent_loop_enabled() -> bool:
    """BATONGATE_AGENT_LOOP: default on; "0"/"off"/"false"/"no" disables."""
    return os.environ.get("BATONGATE_AGENT_LOOP", "on").strip().lower() not in (
        "0", "off", "false", "no")
def sie_agent_triage(diff: str, verdict: str, ctx: dict) -> dict:
    """Production triage sidecar (annotate-only). Never raises, never sets verdict."""
    if not agent_loop_enabled():
        return {"skipped": "disabled"}
    try:
        from src.agent.triage import run_triage
        return run_triage(diff, verdict, ctx)
    except Exception as exc:  # noqa: BLE001
        return {"skipped": f"{type(exc).__name__}"}
def sie_guard(diff: str) -> dict:
    """Run the pinned PII extractor and generative guard via the SIE adapter."""
    from src.gate.freeze_leak import freeze_or_pass

    decision = freeze_or_pass(diff)
    return {
        "label": decision.guard_label,
        "redacted_text": decision.redacted_text,
        "reasons": decision.reasons,
        "metering": decision.metering,
        "models": decision.models,
    }


_MODEL_PROBES: dict[str, dict] = {}
_API_STARTUP_ID = secrets.token_urlsafe(24)
PREWARM_RECEIPT_PATH = DEFAULT_PREWARM_RECEIPT_PATH
try:
    _PREWARM_MODELS = load_prewarm_models()
except Exception:
    _PREWARM_MODELS = ()


def _current_prewarm_status() -> PrewarmStatus | None:
    """Return only receipt evidence scoped to this API process and rules."""
    if not _PREWARM_MODELS:
        return None
    return read_prewarm_status(
        PREWARM_RECEIPT_PATH,
        startup_id=_API_STARTUP_ID,
        expected_models=_PREWARM_MODELS,
    )


def _run_guard(diff: str, guard_fn) -> tuple[dict, dict | None]:
    """Adapt the existing guard adapter to policy input; errors are fail-closed."""
    try:
        response = guard_fn(diff)
        if not isinstance(response, dict) or not isinstance(response.get("label"), str):
            return {"guard_label": "malformed"}, None
        raw = response.get("raw")
        raw_metering = response.get("metering")
        if isinstance(raw_metering, list):
            metering = {"calls": list(raw_metering)}
        elif isinstance(raw_metering, dict):
            metering = sanitize_metering(raw_metering)
        else:
            metering = request_metering(raw) if isinstance(raw, dict) else None
        model = response.get("model")
        if isinstance(model, str) and response["label"] in {"safe", "unsafe", "controversial"}:
            _MODEL_PROBES[model] = {"loaded_at": time.time()}
        models = response.get("models")
        if response["label"] == "safe" and isinstance(models, list):
            for model_id in models:
                if isinstance(model_id, str) and model_id:
                    _MODEL_PROBES[model_id] = {"loaded_at": time.time()}
        policy_results = {"guard_label": response["label"]}
        redacted_text = response.get("redacted_text")
        if isinstance(redacted_text, str) and redacted_text:
            policy_results["redacted_text"] = redacted_text
        reasons = response.get("reasons")
        if isinstance(reasons, list):
            policy_results["assessment_reasons"] = [
                reason for reason in reasons if isinstance(reason, str)
            ]
        return policy_results, metering
    except Exception:
        return {"guard_label": "error"}, None


def build_verdict(diff: str, budget_cents: int = 20, sie_results: dict | None = None,
                  sie_request: dict | None = None, remediate_fn="auto", guard_fn=None,
                  leak_fn=None, narrate_fn=None, decide_fn=None, agent_fn=None) -> dict:
    """Real pipeline: route_query (AST blast radius) -> policy.evaluate
    (fail-closed) -> remediate when YELLOW. Stamps served_by / cost / latency.

    ``guard_fn`` is the offline test seam. Production uses ``sie_guard``.
    Absent/error/malformed output blocks; missing metering remains unknown.

    ``leak_fn`` (M2 leak scan), ``narrate_fn`` and ``decide_fn`` (advisory
    lanes) default to ``None`` = skipped, like ``remediate_fn=None``; the /gate
    routes always pass the production functions. The leak scan runs on the
    redacted text after the deterministic veto and the guard vote, and only when
    the guard has not already blocked (RED regardless, so the embed call would
    add nothing). ``leak_scan`` itself short-circuits patches with no added
    lines. Advisory lanes can never change ``verdict``.
    """
    t0 = time.monotonic()
    stages: list[dict] = []
    local_veto = deterministic_veto(diff)
    stages.append(_stage("deterministic_veto", (time.monotonic() - t0) * 1000,
                         "failed" if local_veto is not None else "passed"))

    # M1 — AST blast radius decides route; SIE rerank inside is advisory only.
    if local_veto is not None:
        sie_results = {"guard_label": "error"}
    elif sie_results is None:
        t_guard = time.monotonic()
        sie_results, adapter_metering = _run_guard(diff or "", guard_fn or sie_guard)
        stages.append(_stage("guard", (time.monotonic() - t_guard) * 1000,
                             "passed" if sie_results.get("guard_label") == "safe" else "failed"))
        if sie_request is None:
            sie_request = {"request": adapter_metering} if adapter_metering is not None else None
    if local_veto is not None:
        stages.append(_stage("guard", None, "skipped"))
        stages.append(_stage("route", None, "skipped"))
        route = "quarantine"
        tests_needed = []
        route_reasons: list[str] = []
        auth_surface = False
        margin = 0.0
        rerank_metering: list[dict] = []
    else:
        t_route = time.monotonic()
        try:
            from src.gate.router import route_query  # type: ignore
            files = {"patch.py": diff} if diff else {}
            plan = route_query(diff or "", [], files=files)
            route = plan.route
            plan_tests = getattr(plan, "tests_to_run", None)
            if isinstance(plan_tests, list) and plan_tests:
                tests_needed = [t for t in plan_tests if isinstance(t, str) and t]
            else:  # older RouteDecision: fall back to the top intent
                tests_needed = [plan.top_intent] if getattr(plan, "top_intent", "") else []
            plan_reasons = getattr(plan, "reasons", None)
            route_reasons = [r for r in plan_reasons if isinstance(r, str) and r] \
                if isinstance(plan_reasons, list) else []
            auth_surface = "auth_surface_changed" in route_reasons
            margin = float(getattr(plan, "margin", 0.0) or 0.0)
            rerank_metering = list(getattr(plan, "metering", []) or [])
            stages.append(_stage("route", (time.monotonic() - t_route) * 1000, "passed"))
        except Exception:
            stages.append(_stage("route", (time.monotonic() - t_route) * 1000, "failed"))
            route = "quarantine"
            tests_needed = []
            route_reasons = ["router_error"]
            auth_surface = False
            margin = 0.0
            rerank_metering = []

    # M3 — fail-closed guard. Missing/invalid vote => BLOCK (evaluate enforces).
    t_policy = time.monotonic()
    if local_veto is not None:
        guard = local_veto
    else:
        try:
            from src.guard.policy import evaluate  # type: ignore
            policy_text = sie_results.get("redacted_text") if isinstance(sie_results, dict) else None
            if not isinstance(policy_text, str) or not policy_text:
                policy_text = diff or ""
            guard = evaluate(policy_text, sie_results or {"guard_label": "error"})
            assessment_reasons = sie_results.get("assessment_reasons", [])
            if isinstance(assessment_reasons, list):
                guard["reasons"].extend(
                    reason for reason in assessment_reasons if isinstance(reason, str)
                )
        except Exception:
            guard = {"action": "block", "reasons": ["guard-error"]}
    action = guard.get("action", "block")
    reasons = list(guard.get("reasons", []))
    # Narrow deterministic auth rule (src/guard/auth_rules.py): only when the
    # router saw an auth surface (or could not parse the diff). Never relaxes.
    if local_veto is None and action != "block" and (
            auth_surface or any(r.startswith("diff_unparseable") for r in route_reasons)):
        try:
            from src.guard.auth_rules import check_auth_guard  # type: ignore
            auth_hit = check_auth_guard(diff or "")
        except Exception:
            auth_hit = {"reasons": ["auth_rule_parse_error",
                                    "deterministic rule; human review still required"]}
        if auth_hit is not None:
            action = "block"
            reasons.extend(auth_hit["reasons"])

    if local_veto is None:
        stages.append(_stage("policy", (time.monotonic() - t_policy) * 1000,
                             "failed" if action == "block" else "passed"))
    else:
        stages.append(_stage("policy", None, "skipped"))

    # M2 - leak scan on the REDACTED text. Contaminated/error => RED (fail closed).
    leak_metering: list[dict] = []
    leak_stage = _stage("leak_scan", None, "skipped")
    if local_veto is None and leak_fn is not None and action != "block":
        t_leak = time.monotonic()
        leak_text = sie_results.get("redacted_text") if isinstance(sie_results, dict) else None
        if not isinstance(leak_text, str) or not leak_text:
            leak_text = diff or ""
        leak_code, leak_metering = extras.run_leak(leak_text, leak_fn)
        leak_stage = _stage("leak_scan", (time.monotonic() - t_leak) * 1000,
                            "failed" if leak_code is not None else "passed")
        if leak_code is not None:
            action = "block"
            reasons.append(leak_code)
    stages.append(leak_stage)

    remediation = None
    color = map_verdict(action)
    # Reasons that caused the verdict come first; informational codes (pii_redacted,
    # lockfile elision, router reason codes) follow. Deduped, capped at 8.
    causes = [r for r in reasons if not is_informational(r)]
    notes = [r for r in reasons if is_informational(r)]
    if not reasons:
        causes = [f"route:{route} margin:{margin:.2f}"]
    why = list(dict.fromkeys([*causes, *notes, *route_reasons]))[:8]

    # Quarantine (unknown blast radius) can never be GREEN — needs human/agent.
    if color == "GREEN" and route == "quarantine":
        color = "YELLOW"
        why = (why + ["quarantine: unknown blast radius, human review required"])[:8]

    # YELLOW -> bounded remediation agent (proposes; gate disposes).
    remediation_stage = _stage("remediation", None, "skipped")
    if color == "YELLOW":
        t_rem = time.monotonic()
        remediation = _maybe_remediate(diff or "", tests_needed or ["uncovered-change"], remediate_fn)
        if remediate_fn is not None:
            remediation_stage = _stage(
                "remediation", (time.monotonic() - t_rem) * 1000,
                "passed" if remediation and remediation.get("status") == "verified"
                else "unknown" if not remediation or remediation.get("status") == "unavailable" else "failed")
        # Callback claims cannot upgrade YELLOW. Only POST /gate/recheck can,
        # and only for a server-recorded verified proposal on the same diff.
        if remediation and remediation.get("status") == "verified":
            note = "remediation proposal verified in sandbox: POST /gate/recheck to confirm"
        else:
            note = "remediation pending: verified candidate and full gate re-check unavailable"
        why = (why + [note])[:8]

    raw_primary_calls = _raw_request_calls(sie_request)
    extra_calls = [*rerank_metering, *leak_metering]
    complete_calls = [*(raw_primary_calls or []), *extra_calls]
    combined_metering = merge_metering(request_metering(sie_request), extra_calls)
    cost_usd, accounting_veto = _account_cost(complete_calls, combined_metering, budget_cents)
    if accounting_veto == "metering":
        color, why = "RED", (["metering error: complete cost accounting unavailable"] + why)[:8]
    elif accounting_veto == "budget":
        color, why = "RED", (["budget veto: cum_cost over budget"] + why)[:8]
    served_by = served_by_from_request({"request": combined_metering} if combined_metering is not None else None)

    # Advisory lanes: verdict is final here. They get reason codes and counts only.
    stages.append(remediation_stage)
    summary = None
    advisory = None
    advisory_stage = _stage("advisory", None, "skipped")
    if narrate_fn is not None or decide_fn is not None:
        t_adv = time.monotonic()
        guard_label = sie_results.get("guard_label") if isinstance(sie_results, dict) else None
        context = extras.diff_context(
            diff or "", route, guard_label, bool(guard.get("fail_closed", color == "RED")))
        informational = [r for r in why if is_informational(r) or r in route_reasons]
        summary, advisory, advisory_calls = extras.run_advisory(
            color, why, context, narrate_fn, decide_fn, informational=informational)
        advisory_stage = _stage("advisory", (time.monotonic() - t_adv) * 1000, "passed")
        if advisory_calls:
            complete_calls = [*complete_calls, *advisory_calls]
            combined_metering = merge_metering(combined_metering, advisory_calls)
            cost_usd, _ = _account_cost(complete_calls, combined_metering, budget_cents)

    stages.append(advisory_stage)
    latency_ms = int((time.monotonic() - t0) * 1000)
    evidence_id = make_evidence_id(diff or "", color)
    # Agentic triage sidecar: runs after the verdict is final and only annotates.
    # ``color`` and everything above are never read back from the sidecar.
    agent_block = None
    if agent_fn is not None:
        t_agent = time.monotonic()
        try:
            agent_block = agent_fn(diff or "", color, {
                "sie_results": dict(sie_results) if isinstance(sie_results, dict) else None})
            if not isinstance(agent_block, dict):
                agent_block = {"skipped": "invalid_result"}
        except Exception as exc:  # noqa: BLE001 - sidecar can never break the gate
            agent_block = {"skipped": f"{type(exc).__name__}"}
        stages.append(_stage("agent_loop", (time.monotonic() - t_agent) * 1000,
                             "skipped" if "skipped" in agent_block else "passed"))
    return {
        "verdict": color,
        "route_source": "deterministic-veto" if local_veto is not None else "sie-guard",
        "why": why,
        "tests_to_run": tests_needed,
        "owner_to_tag": "",
        "evidence_id": evidence_id,
        "served_by": served_by,
        "cost_usd": cost_usd,
        "cost_estimate": estimate_cost(combined_metering),
        "metering": combined_metering,
        "latency_ms": latency_ms,
        "summary": summary,
        "advisory": advisory,
        "remediation": remediation,
        "stages": stages,
        "agent_loop": agent_block,
    }


def is_informational(code: str) -> bool:
    """Codes that describe the input but never decide a verdict."""
    return isinstance(code, str) and (
        code == "pii_redacted" or code.startswith("lockfile_hunks_elided"))


def _stage(name: str, ms: float | None, status: str) -> dict:
    """One pipeline stage: measured wall ms (None if not run) and an honest status."""
    return {"name": name, "ms": None if ms is None else round(ms, 1), "status": status}


def _account_cost(complete_calls: list, combined: dict | None,
                  budget_cents: int) -> tuple[float | None, str | None]:
    """Return ``(cost_usd, veto)`` with veto in {None, "metering", "budget"}."""
    metering_request = {"request": combined} if combined is not None else None
    if len(complete_calls) > MAX_METERING_CALLS:
        costs = _complete_call_costs(complete_calls)
        cost = _sum_costs(costs) if costs is not None else None
        if cost is None:
            return None, "metering"
        return cost, "budget" if _costs_exceed_budget(costs, budget_cents) else None
    cost = cost_from_request(metering_request)
    return cost, "budget" if cost_exceeds_budget(metering_request, budget_cents) else None


LEDGER_PATH = "ledger/audit.jsonl"


def _append_ledger(entry: dict) -> None:
    """Append one privacy-preserving metering row; expose WORM failures."""
    import hashlib
    from src.ledger.worm import append

    append(LEDGER_PATH, {
        "action": "gate.verdict",
        "verdict": entry.get("verdict"),
        "evidence_id": entry.get("evidence_id"),
        "input_sha256": hashlib.sha256((entry.get("diff") or "").encode()).hexdigest(),
        "served_by": entry.get("served_by"),
        "cost_usd": entry.get("cost_usd"),
        "metering": entry.get("metering"),
        "latency_ms": entry.get("latency_ms", 0),
        "why": entry.get("why", []),
        **({"source": src} if (src := github_pr.ledger_source(entry.get("source"))) else {}),
    })


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/healthz")
def healthz():
    status = _current_prewarm_status()
    loaded = bool(status and status.loaded)
    return {
        "status": "ok",
        "loaded": loaded,
        "startup_id": _API_STARTUP_ID,
        "prewarm_roles": [model.role for model in _PREWARM_MODELS],
        "prewarm_models": [model.model_id for model in status.models] if loaded else [],
        "warm_ms": status.warm_ms if loaded else None,
    }


@app.get("/v1/models/{model_id:path}/status")
def model_status(model_id: str):
    """OUR wrapper route (SIE has no such route — see BUILD_RULES §2).
    Backed by SIE /v1/models or /ws/status when reachable, honest 'unverified' otherwise."""
    # Same source of truth as GET /v1/models: the prewarm receipt first, then probes.
    try:
        receipt = _current_prewarm_status()
    except Exception:
        receipt = None
    if receipt and receipt.loaded and any(m.model_id == model_id for m in receipt.models):
        return {"id": model_id, "state": "loaded", "loaded": True,
                "observed_at": receipt.created_at, "source": "prewarm-receipt"}
    probe = _MODEL_PROBES.get(model_id)
    if probe is not None:
        return {"id": model_id, "state": "loaded", "loaded": True,
                "observed_at": probe["loaded_at"]}
    return {"id": model_id, "state": "unknown", "loaded": False,
            "note": "no successful SIE probe has been observed"}


@app.get("/metrics")
def metrics():
    if _METRICS:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
    return {
        "status": "unavailable",
        "reason": "prometheus-client-not-installed",
        "metrics": None,
    }


@app.get("/")
def index():
    return {
        "service": "BatonGate",
        "endpoints": {
            "POST /gate": "gate a diff or a GitHub PR link (GREEN/YELLOW/RED)",
            "POST /v1/github/pr": "fetch a GitHub PR diff + metadata by link",
            "POST /gate/recheck": "confirm a verified remediation proposal",
            "GET /ui": "cockpit",
            "GET /healthz": "readiness",
            "GET /routing": "routing thresholds from rules.yaml",
            "GET /metrics": "prometheus metrics",
            "GET /v1/models/{id}/status": "model probe state",
            "GET /v1/_debug/recent": "last 20 verdicts",
            "GET /v1/decisions": "ledger decisions, newest first (limit, before_seq)",
            "GET /v1/decisions/{evidence_id}": "one decision with prev/next neighbors",
            "GET /v1/ledger/verify": "re-verify the WORM hash chain",
            "GET /v1/evals/latest": "newest eval report (live preferred)",
            "GET /v1/models": "configured models with probe-derived status",
            "GET /v1/decisions/{evidence_id}/bundle": "batongate/v1 decision bundle built from the ledger",
            "GET /v1/evidence/run": "run evidence built live from the ledger and prewarm receipt",
            "POST /v1/verify": "verify a bundle or run evidence against the server ledger",
        },
    }


@app.get("/ui", include_in_schema=False)
def ui():
    """Serve the cockpit same-origin so its relative fetches reach this API."""
    page = _REPO_ROOT / "ui" / "cockpit.html"
    if not page.is_file():
        raise HTTPException(status_code=404, detail="cockpit.html not found")
    return FileResponse(page, media_type="text/html")


@app.get("/routing")
def routing():
    try:
        from src.gate.router import load_thresholds  # type: ignore
        rules = load_thresholds(str(_REPO_ROOT / "rules.yaml"))
        thresholds = rules["thresholds"]
        routing_cfg = rules["routing"]
        return {
            "policy": "staged #1044",
            "cutoff": routing_cfg["shed_cutoff_normal"],
            "burst_cutoff": routing_cfg["shed_cutoff_burst"],
            "route_threshold": thresholds["route_threshold"],
            "rerank_margin": thresholds["rerank_margin"],
            "pools": "guard-isolated",
        }
    except Exception:
        raise HTTPException(status_code=503, detail="rules.yaml unavailable or incomplete")


@app.get("/v1/_debug/recent")
def recent():
    return {"requests": get_recent()}


def _finish(result: dict, diff: str, response: Response) -> GateVerdict:
    """Ledger, recent ring, metrics and response shaping shared by gate routes."""
    response.headers["X-BatonGate-Route"] = result["route_source"]
    try:
        _append_ledger({**result, "diff": diff})
    except Exception:
        result["verdict"] = "RED"
        result["evidence_id"] = make_evidence_id(diff, "RED")
        result["why"] = (result["why"] + ["evidence write failed"])[:8]
        if result.get("agent_loop") is not None:
            result["agent_loop"] = {"skipped": "evidence_write_failed"}
        response.status_code = 503
    record_recent({
        "id": result["evidence_id"],
        "verdict": result["verdict"],
        "why": result["why"],
        "served_by": result["served_by"],
        "cost": result["cost_usd"],
        "metering": result["metering"],
        "latency": result["latency_ms"],
        "summary": result.get("summary"),
        "advisory": result.get("advisory"),
        "source": result.get("source"),
    })
    if _METRICS:
        _ROUTES.labels(result["verdict"]).inc()
        _LAT.observe(result["latency_ms"])
        if result["cost_usd"] is not None:
            _COST.observe(result["cost_usd"])
    return GateVerdict(
        verdict=result["verdict"],
        why=result["why"],
        tests_to_run=result["tests_to_run"],
        owner_to_tag=result["owner_to_tag"],
        evidence_id=result["evidence_id"],
        served_by=result["served_by"],
        cost_usd=result["cost_usd"],
        cost_estimate=result.get("cost_estimate"),
        metering=result["metering"],
        latency_ms=result["latency_ms"],
        summary=result.get("summary"),
        advisory=result.get("advisory"),
        remediation=result.get("remediation"),
        stages=result.get("stages"),
        source=result.get("source"),
        agent_loop=result.get("agent_loop"),
    )


def _not_ready_result(diff: str) -> dict:
    return {
        "verdict": "RED",
        "route_source": "prewarm-readiness",
        "why": ["prewarm readiness receipt missing, stale, or invalid"],
        "tests_to_run": [],
        "owner_to_tag": "",
        "evidence_id": make_evidence_id(diff, "RED"),
        "served_by": None,
        "cost_usd": None,
        "metering": None,
        "latency_ms": 0,
    }


# ---------------------------------------------------------------------------
# Idempotent re-gate (pr_url only). Key: repo + PR + head_sha + sha256(diff) +
# policy revision + budget. Cached payloads are the server's own earlier output,
# held in memory and re-validated against the WORM ledger on every hit. A hit
# makes zero SIE calls and appends no ledger row (the chain already holds the
# evidence; a duplicate row would add nothing and make repeats non-idempotent).
# A restart empties the cache, which only costs one full gate.
# ---------------------------------------------------------------------------
_GATE_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_GATE_CACHE_MAX = 256
_GATE_CACHE_LOCK = threading.Lock()
_DEGRADED_PREFIXES = ("guard-error", "router_error", "metering error", "budget veto",
                      "evidence write failed")
_REAL_GUARD_CODES = {"guard:unsafe", "guard:controversial"}
_REVISION_FILES = ("rules.yaml", "policies/guard.yaml", "policies/thresholds.lock.json")


def clear_gate_cache() -> None:
    with _GATE_CACHE_LOCK:
        _GATE_CACHE.clear()


def _policy_revision() -> str:
    """Hash of the policy inputs a verdict depends on; any change is a cache miss."""
    h = hashlib.sha256()
    for rel in _REVISION_FILES:
        try:
            h.update((_REPO_ROOT / rel).read_bytes())
        except OSError:
            h.update(b"absent")
        h.update(b"\0")
    h.update(b"agent_loop=1" if agent_loop_enabled() else b"agent_loop=0")
    return h.hexdigest()


def _gate_cache_key(source: object, diff: str, budget_cents: int) -> tuple | None:
    if not isinstance(source, dict):
        return None
    fields = tuple(source.get(k) for k in ("owner", "repo", "number", "head_sha"))
    if not all(fields):
        return None
    return (*fields, hashlib.sha256(diff.encode()).hexdigest(), budget_cents, _policy_revision())


def _cacheable(payload: dict) -> bool:
    """Only settled verdicts. Transient failures (guard/router/leak/metering) never cache."""
    why = [w for w in payload.get("why", []) if isinstance(w, str)]
    for w in why:
        if w.startswith(_DEGRADED_PREFIXES) or w == extras.LEAK_ERROR:
            return False
        if w.startswith("guard:") and w not in _REAL_GUARD_CODES:
            return False
    return payload.get("verdict") in ("GREEN", "YELLOW", "RED") and bool(payload.get("evidence_id"))


def _ledger_proves(payload: dict, diff: str, source: dict) -> bool:
    """True iff the intact ledger holds this evidence_id for this diff and PR head."""
    from src.ledger.worm import verify
    want_src = github_pr.ledger_source(source)
    diff_sha = hashlib.sha256(diff.encode()).hexdigest()
    try:
        if not os.path.exists(LEDGER_PATH) or not verify(LEDGER_PATH):
            return False
        with open(LEDGER_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line).get("entry")
                except (ValueError, AttributeError):
                    continue
                if (isinstance(e, dict) and e.get("action") == "gate.verdict"
                        and e.get("evidence_id") == payload["evidence_id"]
                        and e.get("verdict") == payload["verdict"]
                        and e.get("input_sha256") == diff_sha
                        and e.get("source") == want_src):
                    return True
    except Exception:  # noqa: BLE001 - any doubt is a miss
        return False
    return False


def _gate_cache_get(key: tuple | None, diff: str, source: dict) -> dict | None:
    if key is None:
        return None
    with _GATE_CACHE_LOCK:
        payload = _GATE_CACHE.get(key)
    if payload is None:
        return None
    if (payload["evidence_id"] != make_evidence_id(diff, payload["verdict"])
            or not _ledger_proves(payload, diff, source)):
        with _GATE_CACHE_LOCK:
            _GATE_CACHE.pop(key, None)
        return None
    return payload


def _gate_cache_put(key: tuple | None, payload: dict) -> None:
    if key is None or not _cacheable(payload):
        return
    with _GATE_CACHE_LOCK:
        _GATE_CACHE[key] = payload
        _GATE_CACHE.move_to_end(key)
        while len(_GATE_CACHE) > _GATE_CACHE_MAX:
            _GATE_CACHE.popitem(last=False)


@app.get("/v1/comments/{evidence_id}")
def get_comment(evidence_id: str):
    """Dry-run PR comment markdown for an evidence id (strict id format; 404 otherwise)."""
    md = comment_log.read_comment_log(evidence_id)
    if md is None:
        raise HTTPException(status_code=404, detail="comment not found")
    return Response(content=md, media_type="text/markdown; charset=utf-8")


@app.post("/gate", response_model=GateVerdict)
def gate(req: GateRequest, response: Response, request: Request):
    status = _current_prewarm_status()
    diff, source = req.diff or "", None
    if req.pr_url and status and status.loaded:
        # Fetch failures are not gate runs: return the error, never a RED verdict.
        try:
            github_pr.check_local_rate(request)
            fetched = github_pr.fetch_for_url(req.pr_url)
        except GitHubPRError as exc:
            return exc.response()
        diff, source = fetched["diff"], fetched["source"]
    cache_key = _gate_cache_key(source, diff, req.budget_cents) if req.pr_url else None
    if source is not None and status and status.loaded:
        cached = _gate_cache_get(cache_key, diff, source)
        if cached is not None:
            response.headers["X-BatonGate-Route"] = cached["route_source"]
            payload = {k: v for k, v in cached.items() if k != "route_source"}
            out = GateVerdict(**payload, cache={
                "hit": True, "evidence_id": cached["evidence_id"],
                "head_sha": source.get("head_sha")})
            out.would_post = comment_log.would_post(
                out.model_dump(exclude={"would_post", "cache"}), diff)
            return out
    if not status or not status.loaded:
        result = _not_ready_result(diff or req.pr_url or "")
        response.status_code = 503
    else:
        result = build_verdict(
            diff, req.budget_cents, guard_fn=sie_guard,
            leak_fn=sie_leak, narrate_fn=sie_narrate, decide_fn=sie_decide,
            agent_fn=sie_agent_triage)
        if source is not None:
            result["source"] = source
    out = _finish(result, diff, response)
    # Dry-run comment log: after verdict and ledger are final; display-only.
    out.would_post = comment_log.would_post(out.model_dump(exclude={"would_post", "cache"}), diff)
    if req.pr_url and source is not None:
        out.cache = {"hit": False}
        if response.status_code in (None, 200):
            _gate_cache_put(cache_key, {
                **out.model_dump(exclude={"would_post", "cache"}),
                "route_source": result["route_source"]})
    return out


@app.post("/gate/recheck", response_model=GateVerdict)
def gate_recheck(req: RecheckRequest, response: Response):
    """Upgrade to GREEN only with server-side proof, else report the real gate verdict.

    Requires (all): readiness, a proposal id this server recorded as ``verified``,
    its patch_sha256 equal to sha256(diff), and a fresh full gate on the same diff
    that is not RED. Anything else keeps the fresh gate result (never upgrades).
    """
    status = _current_prewarm_status()
    if not status or not status.loaded:
        response.status_code = 503
        return _finish(_not_ready_result(req.diff), req.diff, response)
    result = build_verdict(
        req.diff, req.budget_cents, guard_fn=sie_guard, remediate_fn=None,
        leak_fn=sie_leak, narrate_fn=sie_narrate, decide_fn=sie_decide)
    proposal = extras.PROPOSALS.get(req.proposal_id)
    trusted = (
        proposal is not None
        and proposal.get("status") == "verified"
        and proposal.get("patch_sha256") == extras.sha256_text(req.diff)
    )
    if result["verdict"] == "YELLOW" and trusted:
        result["verdict"] = "GREEN"
        # The pending-remediation note described the YELLOW result this recheck replaces.
        kept = [r for r in result["why"] if not r.startswith("remediation pending")]
        result["why"] = (kept + ["recheck: verified remediation + full gate not RED"])[:8]
        result["evidence_id"] = make_evidence_id(req.diff, "GREEN")
        result["summary"] = result["advisory"] = None  # they described the YELLOW result
    elif result["verdict"] != "RED" and not trusted:
        result["why"] = (result["why"] + ["recheck: proposal unknown, unverified, or for a different diff"])[:8]
    return _finish(result, req.diff, response)
