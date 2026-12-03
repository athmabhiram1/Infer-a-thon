"""BlastRadius Gate API — FastAPI. SIE senses, deterministic Python decides. Fail-closed."""
from collections import deque
from fastapi import BackgroundTasks, FastAPI, Response
from pydantic import BaseModel, Field

try:
    from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST  # type: ignore
    _METRICS = True
    _ROUTES = Counter("blastradius_routes_total", "Gate verdicts", ["verdict"])
    _LAT = Histogram("blastradius_latency_ms", "Gate latency ms")
    _COST = Histogram("blastradius_cost_usd", "Cost per verdict")
except Exception:
    _METRICS = False

app = FastAPI(title="BlastRadius Gate")


class GateRequest(BaseModel):
    repo_url: str | None = None
    diff: str | None = None
    budget_cents: int = 20


class GateVerdict(BaseModel):
    verdict: str = Field(pattern="^(GREEN|YELLOW|RED)$")
    why: list[str] = []
    tests_to_run: list[str] = []
    owner_to_tag: str = ""
    evidence_id: str = ""
    served_by: str | None = None
    cost_usd: float = 0.0
    latency_ms: int = 0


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


def served_by_from_request(result: dict | None) -> str | None:
    """Stamp served_by from SIE result["request"]. Absent/unknown => None.

    Never fabricate: only known routing tokens map to local|remote.
    """
    try:
        req = (result or {}).get("request") or {}
        served = req.get("served_by")
    except Exception:
        return None
    if served in ("local", "dedicated"):
        return "local"
    if served in ("remote", "relay"):
        return "remote"
    return None


def cost_from_request(result: dict | None) -> float:
    """Cost in USD from SIE result["request"]. Absent/unparseable => 0.0."""
    try:
        req = (result or {}).get("request") or {}
        for key in ("credits_debited", "cost_usd", "cost"):
            if req.get(key) is not None:
                return float(req[key])
    except Exception:
        pass
    return 0.0


_RECENT: deque = deque(maxlen=20)


def record_recent(entry: dict) -> dict:
    """Append one row to the in-memory ring buffer (last 20 kept)."""
    row = {
        "id": entry.get("id", ""),
        "verdict": entry.get("verdict", ""),
        "why": entry.get("why", []),
        "served_by": entry.get("served_by"),
        "cost": entry.get("cost", 0.0),
        "latency": entry.get("latency", 0),
    }
    _RECENT.append(row)
    return row


def get_recent() -> list:
    return list(_RECENT)


def clear_recent() -> None:
    _RECENT.clear()


def _maybe_remediate(diff: str, tests_needed: list, remediate_fn) -> dict | None:
    """Run the YELLOW remediation agent. Guarded import; stub if missing.

    remediate_fn: "auto" (lazy-import src.agent.remediate), a callable, or
    None (skip — used by fast hermetic tests). Never raises.
    """
    if remediate_fn is None:
        return None
    try:
        if remediate_fn == "auto":
            from src.agent.remediate import remediate as fn  # type: ignore
        else:
            fn = remediate_fn
        import tempfile
        try:
            from src.gate.router import load_thresholds  # type: ignore
            rules = load_thresholds()
        except Exception:
            rules = {}
        with tempfile.TemporaryDirectory(prefix="gate_remediate_") as sandbox:
            return fn(diff, tests_needed, sandbox, rules)
    except Exception:
        return None


def build_verdict(diff: str, budget_cents: int = 20, sie_results: dict | None = None,
                  sie_request: dict | None = None, remediate_fn="auto") -> dict:
    """Real pipeline: route_query (AST blast radius) -> policy.evaluate
    (fail-closed) -> remediate when YELLOW. Stamps served_by / cost / latency.

    sie_results: guard vote dict (absent => fail-closed BLOCK, never ALLOW).
    sie_request: SIE result["request"]-shaped dict for metering (absent => 0.0/None).
    """
    import time
    t0 = time.monotonic()

    # M1 — AST blast radius decides route; SIE rerank inside is advisory only.
    try:
        from src.gate.router import route_query  # type: ignore
        files = {"patch.py": diff} if diff else {}
        plan = route_query(diff or "", [], files=files)
        route = plan.route
        tests_needed = [plan.top_intent] if getattr(plan, "top_intent", "") else []
        margin = float(getattr(plan, "margin", 0.0) or 0.0)
    except Exception:
        route = "quarantine"
        tests_needed = []
        margin = 0.0

    # M3 — fail-closed guard. Missing/invalid vote => BLOCK (evaluate enforces).
    try:
        from src.guard.policy import evaluate  # type: ignore
        guard = evaluate(diff or "", sie_results or {"guard_label": "error"})
        action = guard.get("action", "block")
        reasons = list(guard.get("reasons", []))
    except Exception:
        action, reasons = "block", ["guard-error"]

    color = map_verdict(action)
    why = list(reasons) or [f"route:{route} margin:{margin:.2f}"]

    # Quarantine (unknown blast radius) can never be GREEN — needs human/agent.
    if color == "GREEN" and route == "quarantine":
        color = "YELLOW"
        why = (why + ["quarantine: unknown blast radius, human review required"])[:8]

    # YELLOW -> bounded remediation agent (proposes; gate disposes).
    if color == "YELLOW":
        agent = _maybe_remediate(diff or "", tests_needed or ["uncovered-change"], remediate_fn)
        if isinstance(agent, dict) and agent.get("verdict") == "GREEN":
            color = "GREEN"
            why = (why + [f"agent-fix: {agent.get('test_path', '?')} pytest rc={agent.get('pytest_rc')}"])[:8]

    served_by = served_by_from_request(sie_request)
    cost_usd = cost_from_request(sie_request)
    if cost_usd > (budget_cents / 100.0):
        color, why = "RED", (why + ["budget veto: cum_cost over budget"])[:8]

    latency_ms = int((time.monotonic() - t0) * 1000)
    evidence_id = make_evidence_id(diff or "", color)
    return {
        "verdict": color,
        "why": why,
        "tests_to_run": tests_needed,
        "owner_to_tag": "",
        "evidence_id": evidence_id,
        "served_by": served_by,
        "cost_usd": cost_usd,
        "latency_ms": latency_ms,
    }


def _append_ledger(entry: dict) -> None:
    """One JSONL line per verdict via the WORM sink (read-only use)."""
    try:
        from src.ledger.worm import append  # type: ignore
        import hashlib
        append("ledger/audit.jsonl", {
            "verdict": entry.get("verdict"),
            "evidence_id": entry.get("evidence_id"),
            "input_sha256": hashlib.sha256((entry.get("diff") or "").encode()).hexdigest(),
            "served_by": entry.get("served_by"),
            "cost_usd": entry.get("cost_usd", 0.0),
            "latency_ms": entry.get("latency_ms", 0),
            "why": entry.get("why", []),
        })
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/v1/models/{model_id:path}/status")
def model_status(model_id: str):
    """OUR wrapper route (SIE has no such route — see BUILD_RULES §2).
    Backed by SIE /v1/models or /ws/status when reachable, honest 'unverified' otherwise."""
    return {"id": model_id, "state": "unverified-live",
            "note": "backed by SIE /v1/models or /ws/status when reachable; startup probe on Serverless"}


@app.get("/metrics")
def metrics():
    if _METRICS:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
    return {"queue_wait_p50_ms": 0, "queue_wait_p95_ms": 0, "preemptions_total": 0}


@app.get("/routing")
def routing():
    return {"policy": "staged #1044", "cutoff": 0.72, "pools": "guard-isolated"}


@app.get("/v1/_debug/recent")
def recent():
    return {"requests": get_recent()}


@app.post("/gate", response_model=GateVerdict)
def gate(req: GateRequest, background_tasks: BackgroundTasks):
    result = build_verdict(req.diff or "", req.budget_cents)
    record_recent({
        "id": result["evidence_id"],
        "verdict": result["verdict"],
        "why": result["why"],
        "served_by": result["served_by"],
        "cost": result["cost_usd"],
        "latency": result["latency_ms"],
    })
    background_tasks.add_task(_append_ledger, {**result, "diff": req.diff or ""})
    if _METRICS:
        _ROUTES.labels(result["verdict"]).inc()
        _LAT.observe(result["latency_ms"])
        _COST.observe(result["cost_usd"])
    return GateVerdict(
        verdict=result["verdict"],
        why=result["why"],
        tests_to_run=result["tests_to_run"],
        owner_to_tag=result["owner_to_tag"],
        evidence_id=result["evidence_id"],
        served_by=result["served_by"],
        cost_usd=result["cost_usd"],
        latency_ms=result["latency_ms"],
    )
