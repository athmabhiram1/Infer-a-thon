"""BlastRadius Gate API — FastAPI gate. SIE decides, LLM narrates. Fail-closed."""
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel, Field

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


@app.get("/routing")
def routing():
    # Static-cacheable policy view. Builder fills from rules.yaml.
    return {"policy": "staged #1044", "cutoff": 0.72, "pools": "guard-isolated"}


@app.get("/metrics")
def metrics():
    return {"queue_wait_p50_ms": 0, "queue_wait_p95_ms": 0, "preemptions_total": 0}


@app.get("/v1/_debug/recent")
def recent():
    return {"requests": []}


@app.post("/gate", response_model=GateVerdict)
def gate(req: GateRequest, background_tasks: BackgroundTasks):
    # M1→M4 pipeline lands here. SIE calls via SIEClient, policy in
    # src/guard/policy.py decides. This stub returns YELLOW until wired —
    # fill per ARCHITECTURE.md, never invent SIE methods.
    background_tasks.add_task(_append_ledger_stub, req.diff or "")
    return GateVerdict(
        verdict="YELLOW",
        why=["stub: wire M1-M4 per ARCHITECTURE.md"],
        tests_to_run=[],
        owner_to_tag="",
        evidence_id="",
        served_by="stage-1-only",
        cost_usd=0.0,
        latency_ms=0,
    )


def _append_ledger_stub(diff: str) -> None:
    return None
