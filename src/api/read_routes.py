"""Read-only API routes for the cockpit UI: ledger decisions, chain verify, evals, models.

Nothing here writes. Ledger rows expose only an allowlist of fields, so raw diffs or
input text can never leave through these routes (``input_sha256`` is allowed).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from src.ledger.worm import verify_detail

router = APIRouter(tags=["read"])

_REPO_ROOT = Path(__file__).resolve().parents[2]
# Overridable for tests (monkeypatch) and deployments (same env var as the SRE routes).
LEDGER_PATH: str = os.environ.get("BATONGATE_AUDIT_LOG", "ledger/audit.jsonl")
EVAL_LIVE_REPORT: Path = _REPO_ROOT / "evals" / "prs" / "live" / "report.json"
EVAL_OFFLINE_REPORT: Path = _REPO_ROOT / "evals" / "prs" / "report.json"
RULES_PATH: Path = _REPO_ROOT / "rules.yaml"

MAX_LIMIT = 200
MAX_EVAL_ROWS = 500
MAX_WHY_ITEMS = 16
MAX_STR = 300

# Per README "SIE model use": role -> (group, sie_call, purpose, code_path)
MODEL_INFO: dict[str, tuple[str, str | None, str, str | None]] = {
    "rerank": ("gate", "score()", "Advisory route reranking of AST candidates", "src/gate/sie_client.py, src/gate/router.py"),
    "pii_ner": ("gate", "extract()", "PII detection with PII labels", "src/gate/freeze_leak.py"),
    "guard_qwen": ("gate", "chat_completions()", "Generative safety guard (user message only)", "src/gate/sie_client.py, src/gate/freeze_leak.py"),
    "embed": ("gate", "encode()", "Leak scan embeddings", "src/freezer/leak.py"),
    "narrate": ("advisory", "chat_completions()", "Narration only, never changes the verdict", "src/gate/narrate.py"),
    "decide": ("advisory", "POST /v1/decisions", "Typed merge-ready decision, advisory only", "src/gate/decide.py"),
    "rerank_cheap_alt": ("script", "score()", "Cheap reranker used by the live demo script", "scripts/sie_live_demo.py"),
    "remediate": ("script", "chat_completions()", "YELLOW remediation proposal; never changes the verdict", "src/agent/remediate.py"),
    "guard_granite": ("configured", None, "Fallback guard, configured only", None),
    "classify": ("configured", None, "Classifier, configured only", None),
    "extract_ner": ("configured", None, "Configured only; same model as pii_ner", None),
}


def _read_ledger() -> list[dict]:
    """Return ledger records (dicts) in file order; unreadable lines are skipped."""
    records: list[dict] = []
    try:
        with open(LEDGER_PATH, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(rec, dict) and isinstance(rec.get("entry"), dict):
                    records.append(rec)
    except (OSError, UnicodeError):
        return []
    return records


def _clip(value: Any) -> Any:
    return value[:MAX_STR] if isinstance(value, str) else value


def _public_decision(rec: dict) -> dict:
    """Allowlisted projection of one gate.verdict ledger record."""
    entry = rec["entry"]
    why = entry.get("why")
    why = [_clip(w) for w in why[:MAX_WHY_ITEMS] if isinstance(w, str)] if isinstance(why, list) else []
    cost = entry.get("cost_usd")
    latency = entry.get("latency_ms")
    out = {
        "seq": rec.get("seq"),
        "evidence_id": entry.get("evidence_id"),
        "verdict": entry.get("verdict"),
        "why": why,
        "served_by": _clip(entry.get("served_by")) if isinstance(entry.get("served_by"), str) else None,
        "cost_usd": cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None,
        "latency_ms": latency if isinstance(latency, (int, float)) and not isinstance(latency, bool) else None,
        "input_sha256": entry.get("input_sha256") if isinstance(entry.get("input_sha256"), str) else None,
        "entry_hash": rec.get("entry_hash"),
        "prev_hash": rec.get("prev_hash"),
    }
    ts = entry.get("ts")
    if isinstance(ts, str):
        out["ts"] = ts
    src = entry.get("source")
    if isinstance(src, dict):  # additive, allowlisted; never the diff
        num = src.get("number")
        out["source"] = {
            "type": _clip(src.get("type")) if isinstance(src.get("type"), str) else None,
            "url": _clip(src.get("url")) if isinstance(src.get("url"), str) else None,
            "owner": _clip(src.get("owner")) if isinstance(src.get("owner"), str) else None,
            "repo": _clip(src.get("repo")) if isinstance(src.get("repo"), str) else None,
            "number": num if isinstance(num, int) and not isinstance(num, bool) else None,
            "head_sha": _clip(src.get("head_sha")) if isinstance(src.get("head_sha"), str) else None,
        }
    return out


def _decisions() -> list[dict]:
    return [r for r in _read_ledger() if r["entry"].get("action") == "gate.verdict"]


def _head_hash(records: list[dict]) -> str | None:
    return records[-1].get("entry_hash") if records else None


@router.get("/v1/decisions")
def list_decisions(
    limit: int = Query(default=50, ge=1, le=MAX_LIMIT),
    before_seq: int | None = Query(default=None, ge=0),
) -> dict:
    records = _read_ledger()
    head = _head_hash(records)
    rows = [r for r in records if r["entry"].get("action") == "gate.verdict"]
    if before_seq is not None:
        rows = [r for r in rows if isinstance(r.get("seq"), int) and r["seq"] < before_seq]
    rows.sort(key=lambda r: r.get("seq", -1), reverse=True)
    page = rows[:limit]
    next_before = page[-1]["seq"] if len(rows) > limit and page else None
    return {
        "items": [_public_decision(r) for r in page],
        "next_before_seq": next_before,
        "head_hash": head,
    }


@router.get("/v1/decisions/{evidence_id}")
def get_decision(evidence_id: str):
    rows = _decisions()
    matches = [r for r in rows if r["entry"].get("evidence_id") == evidence_id]
    if not matches:
        return JSONResponse(status_code=404, content={"detail": "decision not found", "evidence_id": evidence_id})
    rec = matches[-1]  # same diff+verdict can recur; show the most recent
    idx = rows.index(rec)

    def neighbor(other: dict | None) -> dict | None:
        if other is None:
            return None
        return {"evidence_id": other["entry"].get("evidence_id"), "seq": other.get("seq"),
                "entry_hash": other.get("entry_hash")}

    out = _public_decision(rec)
    out["prev"] = neighbor(rows[idx - 1] if idx > 0 else None)
    out["next"] = neighbor(rows[idx + 1] if idx + 1 < len(rows) else None)
    return out


@router.get("/v1/ledger/verify")
def ledger_verify() -> dict:
    return verify_detail(LEDGER_PATH)


def _load_report(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _public_row(row: Any) -> dict | None:
    if not isinstance(row, dict):
        return None
    why = row.get("why")
    cost = row.get("cost_usd")
    return {
        "id": row.get("id"),
        "set": row.get("set"),
        "expected": row.get("expected"),
        "actual": row.get("actual"),
        "match": row.get("match"),
        "latency_ms": row.get("latency_ms"),
        "cost_usd": cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None,
        "why": [_clip(w) for w in why[:MAX_WHY_ITEMS] if isinstance(w, str)] if isinstance(why, list) else [],
    }


@router.get("/v1/evals/latest")
def evals_latest():
    reports = [(p, _load_report(p)) for p in (EVAL_LIVE_REPORT, EVAL_OFFLINE_REPORT)]
    reports = [(p, r) for p, r in reports if r is not None]
    if not reports:
        return JSONResponse(status_code=404, content={"detail": "no eval report found"})
    # Newest generated_utc wins; prefer live on a tie or when timestamps are unusable.
    def key(item: tuple[Path, dict]) -> tuple[str, int]:
        stamp = item[1].get("generated_utc")
        return (stamp if isinstance(stamp, str) else "", 1 if item[0] == EVAL_LIVE_REPORT else 0)
    path, report = max(reports, key=key)
    rows_raw = report.get("rows") if isinstance(report.get("rows"), list) else []
    rows = [r for r in (_public_row(x) for x in rows_raw[:MAX_EVAL_ROWS]) if r is not None]
    latency = report.get("latency_ms") if isinstance(report.get("latency_ms"), dict) else {}
    cost = report.get("cost_usd") if isinstance(report.get("cost_usd"), dict) else {}
    return {
        "mode": report.get("mode"),
        "generated_utc": report.get("generated_utc"),
        "verdict_match": report.get("verdict_match"),
        "verdict_match_rate": report.get("verdict_match_rate"),
        "n": report.get("n"),
        "latency_ms": {"p50": latency.get("p50"), "p95": latency.get("p95")},
        "cost_usd": {
            "metered_rows": cost.get("metered_rows"),
            "unknown_rows": cost.get("unknown_rows"),
            "total_known": cost.get("total_known"),
        },
        "confusion_expected_by_actual": report.get("confusion_expected_by_actual"),
        "rows": rows,
        "rows_truncated": len(rows_raw) > MAX_EVAL_ROWS,
        "source": "live" if path == EVAL_LIVE_REPORT else "offline",
    }


@router.get("/v1/models")
def list_models() -> list[dict]:
    # Imported lazily: main imports this module at import time.
    from src.api import main as api_main

    try:
        import yaml
        with RULES_PATH.open(encoding="utf-8") as handle:
            rules = yaml.safe_load(handle) or {}
        models = rules.get("models") or {}
        if not isinstance(models, dict):
            raise ValueError("models must be a mapping")
    except Exception:
        raise HTTPException(status_code=503, detail="rules.yaml unavailable or incomplete")

    receipt = None
    try:
        receipt = api_main._current_prewarm_status()
    except Exception:
        receipt = None
    receipt_valid = bool(receipt and receipt.loaded)
    receipt_ids = {m.model_id for m in receipt.models} if receipt_valid else set()
    receipt_time = receipt.created_at if receipt_valid else None
    probes = api_main._MODEL_PROBES

    items = []
    for role, model_id in models.items():
        if not isinstance(model_id, str):
            continue
        group, sie_call, purpose, code_path = MODEL_INFO.get(
            role, ("configured", None, "Configured in rules.yaml", None))
        status, probed = "unknown", None
        if model_id in receipt_ids:
            status, probed = "loaded", receipt_time
        elif model_id in probes:
            import datetime as _dt
            status = "loaded"
            probed = _dt.datetime.fromtimestamp(probes[model_id]["loaded_at"], _dt.timezone.utc).isoformat()
        elif receipt_valid:
            status = "not_observed"
        items.append({
            "id": model_id, "role": role, "sie_call": sie_call, "group": group,
            "purpose": purpose, "code_path": code_path, "status": status,
            "last_probed_utc": probed,
        })
    return items
