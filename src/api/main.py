"""BlastRadius Gate API — FastAPI. SIE decides, LLM narrates. Fail-closed."""
from fastapi import FastAPI, BackgroundTasks, Response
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
    served_by: str = ""
    cost_usd: float = 0.0
    latency_ms: int = 0


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/v1/models/{model_id:path}/status")
def model_status(model_id: str):
    """OUR wrapper route (SIE has no such route — see BUILD_RULES §2).
    Backed by SIE /v1/models or /ws/status when reachable; honest 'unverified' otherwise."""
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
    return {"requests": []}


@app.post("/gate", response_model=GateVerdict)
def gate(req: GateRequest, background_tasks: BackgroundTasks):
    from src.guard.policy import evaluate
    import time
    t0 = time.monotonic()
    verdict = evaluate(req.diff or "", {"guard_label": "error"})
    ms = int((time.monotonic() - t0) * 1000)
    color = {"allow": "GREEN", "redact": "YELLOW"}.get(verdict["action"], "RED")
    if _METRICS:
        _ROUTES.labels(color).inc()
        _LAT.observe(ms)
        _COST.observe(0.0)
    background_tasks.add_task(_append_ledger_stub, req.diff or "", color)
    return GateVerdict(
        verdict=color,
        why=verdict["reasons"] or ["stub: wire M1-M4 per ARCHITECTURE.md"],
        tests_to_run=[],
        owner_to_tag="",
        evidence_id="",
        served_by="stage-1-only",
        cost_usd=0.0,
        latency_ms=ms,
    )


def _append_ledger_stub(diff: str, verdict: str) -> None:
    try:
        from src.ledger.worm import append
        import hashlib
        append("ledger/audit.jsonl", {"verdict": verdict,
                                      "input_sha256": hashlib.sha256(diff.encode()).hexdigest()})
    except Exception:
        return None
