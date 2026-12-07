"""Ledger-authenticated verification: decision bundles, live run evidence, POST /v1/verify.

The WORM ledger is the trust root. A file is never trusted for its own claims: every
verdict/hash/head it asserts is compared with the real ledger on the server. Responses
never echo free-form client strings or secrets (only ledger-derived hashes and ids that
match a strict pattern).
"""
from __future__ import annotations

import hmac
import json
import threading
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from src.api import read_routes
from src.ledger.evidence import (
    REQUIRED_KEYS,
    SCHEMA,
    VALID_VERDICTS,
    _payload_digest,
    pack,
    sign,
    validate_run_evidence,
)
from src.ledger.live_evidence import collect_live_run_evidence
from src.ledger.worm import verify_detail

router = APIRouter(tags=["verify"])

MAX_BODY_BYTES = 1024 * 1024
RATE_LIMIT = 30
RATE_WINDOW_S = 60.0


class _Limiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > RATE_WINDOW_S:
                q.popleft()
            if len(q) >= RATE_LIMIT:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


LIMITER = _Limiter()


def _rate_limited(request: Request) -> JSONResponse | None:
    host = request.client.host if request.client else "unknown"
    if LIMITER.allow(host):
        return None
    return JSONResponse(status_code=429, headers={"Retry-After": str(int(RATE_WINDOW_S))},
                        content={"detail": f"rate limit is {RATE_LIMIT} per minute"})


def _eq(a: Any, b: Any) -> bool:
    """Constant-time equality for digest/hash strings; non-strings never equal."""
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    return hmac.compare_digest(a.encode("utf-8", "replace"), b.encode("utf-8", "replace"))


def _gate_rows() -> list[dict]:
    return [r for r in read_routes._read_ledger() if r["entry"].get("action") == "gate.verdict"]


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


# --------------------------------------------------------------------------- bundle

@router.get("/v1/decisions/{evidence_id}/bundle")
def decision_bundle(evidence_id: str, request: Request):
    limited = _rate_limited(request)
    if limited:
        return limited
    rows = _gate_rows()
    matches = [r for r in rows if r["entry"].get("evidence_id") == evidence_id]
    if not matches:
        return JSONResponse(status_code=404, content={"detail": "decision not found"})
    rec = matches[-1]
    entry = rec["entry"]
    idx = rows.index(rec)
    parent = rows[idx - 1]["entry"].get("evidence_id") if idx > 0 else None
    why = entry.get("why")
    reasons = [w for w in why if isinstance(w, str)] if isinstance(why, list) else []
    served_by = entry.get("served_by") if isinstance(entry.get("served_by"), str) else None
    bundle = pack(evidence_id, entry.get("verdict"), reasons, served_by,
                  _num(entry.get("cost_usd")), "", parent_evidence_id=parent)
    # The diff text is never held; the ledger's input hash stands in for the diff hash.
    bundle.pop("diff_bytes", None)
    bundle["diff_sha256"] = entry.get("input_sha256")
    bundle["ledger"] = {
        "seq": rec.get("seq"),
        "entry_hash": rec.get("entry_hash"),
        "prev_hash": rec.get("prev_hash"),
        "input_sha256": entry.get("input_sha256"),
    }
    src = read_routes._public_decision(rec).get("source")
    if src:
        bundle["source"] = src
    bundle["payload_digest"] = _payload_digest(bundle)
    return sign(bundle)


# --------------------------------------------------------------------------- run evidence

def _prewarm_path() -> str:
    from src.api import main as api_main

    return str(api_main.PREWARM_RECEIPT_PATH)


@router.get("/v1/evidence/run")
def run_evidence(request: Request):
    limited = _rate_limited(request)
    if limited:
        return limited
    return collect_live_run_evidence(
        worm_path=read_routes.LEDGER_PATH, prewarm_path=_prewarm_path())


# --------------------------------------------------------------------------- verify

def _check(checks: list, cid: str, label: str, status: str, detail: str) -> str:
    checks.append({"id": cid, "label": label, "status": status, "detail": detail})
    return status


def _finish(kind: str, checks: list, ledger_ran: bool) -> dict:
    failed = [c for c in checks if c["status"] == "fail"]
    warned = [c for c in checks if c["status"] == "warn"]
    ok = not failed and ledger_ran
    if failed:
        summary = f"FAIL: {len(failed)} check(s) failed: " + ", ".join(c["id"] for c in failed)
    elif not ledger_ran:
        summary = "FAIL: the ledger cross-checks could not run"
    else:
        summary = "PASS: verified against the server-side WORM ledger"
        if warned:
            summary += f" ({len(warned)} warning(s))"
    return {"pass": ok, "kind": kind, "verified_against": "ledger", "checks": checks,
            "summary": summary}


def _check_cost(v: Any) -> bool:
    return v is None or (isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0)


def _verify_decision(b: dict) -> dict:
    checks: list[dict] = []
    # structure
    missing = [k for k in REQUIRED_KEYS if k not in b]
    bad = []
    if not missing:
        if not isinstance(b["decision_id"], str) or not b["decision_id"]:
            bad.append("decision_id")
        if b["verdict"] not in VALID_VERDICTS:
            bad.append("verdict")
        if not isinstance(b["reasons"], list) or not all(isinstance(r, str) for r in b["reasons"]):
            bad.append("reasons")
        if not _check_cost(b["cost_usd"]):
            bad.append("cost_usd")
        if not isinstance(b["payload_digest"], str):
            bad.append("payload_digest")
        if not isinstance(b["diff_sha256"], str):
            bad.append("diff_sha256")
        if b["parent_evidence_id"] is not None and not isinstance(b["parent_evidence_id"], str):
            bad.append("parent_evidence_id")
        if b["served_by"] is not None and not isinstance(b["served_by"], str):
            bad.append("served_by")
        if not isinstance(b["signature"], dict) or "unsigned" not in b["signature"]:
            bad.append("signature")
    if missing:
        _check(checks, "structure", "Required keys and types", "fail",
               "missing keys: " + ", ".join(missing))
    elif bad:
        _check(checks, "structure", "Required keys and types", "fail",
               "wrong type or value for: " + ", ".join(bad))
    else:
        _check(checks, "structure", "Required keys and types", "pass",
               f"all {len(REQUIRED_KEYS)} required keys present with valid types")
    struct_ok = checks[-1]["status"] == "pass"

    _check(checks, "schema", "Schema", "pass" if b.get("$schema") == SCHEMA else "fail",
           f"expected {SCHEMA}")

    if struct_ok:
        ok = _eq(_payload_digest(b), b["payload_digest"])
        _check(checks, "digest", "Payload digest recomputed on the server",
               "pass" if ok else "fail",
               "recomputed digest matches payload_digest" if ok
               else "recomputed digest differs from payload_digest: the bundle was altered")
        sig = b["signature"]
        if sig.get("unsigned"):
            _check(checks, "signature", "Signature envelope", "warn",
                   "bundle is UNSIGNED (flagged, not failed). The WORM ledger is the trust root; "
                   "the checks below authenticate this bundle against it.")
        else:
            _check(checks, "signature", "Signature envelope", "pass",
                   "signature envelope present; its cosign identity is not verified server-side. "
                   "The WORM ledger is the trust root.")
    else:
        _check(checks, "digest", "Payload digest recomputed on the server", "skip",
               "skipped: structure invalid")
        _check(checks, "signature", "Signature envelope", "skip", "skipped: structure invalid")

    # ledger lookup
    rows = _gate_rows()
    did = b.get("decision_id")
    matches = [r for r in rows if isinstance(did, str) and r["entry"].get("evidence_id") == did]
    rec = None
    if matches:
        claimed = (b.get("ledger") or {}).get("entry_hash") if isinstance(b.get("ledger"), dict) else None
        rec = next((r for r in matches if _eq(r.get("entry_hash"), claimed)), matches[-1])
    if rec is None:
        _check(checks, "ledger-entry", "Decision exists in the ledger", "fail",
               "no gate.verdict entry with this decision_id exists in the ledger")
        for cid, label in (("verdict-match", "Verdict equals the ledger verdict"),
                           ("content-match", "Reasons, cost and server match the ledger"),
                           ("ledger-link", "Ledger hashes match the real entry"),
                           ("ledger-chain", "Ledger hash chain valid up to the entry"),
                           ("parent-link", "Parent link matches the ledger predecessor")):
            _check(checks, cid, label, "skip", "skipped: decision not found in ledger")
        return _finish("decision-bundle", checks, ledger_ran=False)

    entry = rec["entry"]
    _check(checks, "ledger-entry", "Decision exists in the ledger", "pass",
           f"found at ledger seq {rec.get('seq')}")
    ok = _eq(b.get("verdict"), entry.get("verdict"))
    _check(checks, "verdict-match", "Verdict equals the ledger verdict", "pass" if ok else "fail",
           "bundle verdict equals the ledger verdict" if ok
           else "bundle verdict differs from the ledger verdict")

    why = entry.get("why") if isinstance(entry.get("why"), list) else []
    ledger_reasons = [w for w in why if isinstance(w, str)]
    mism = []
    if b.get("reasons") != ledger_reasons:
        mism.append("reasons")
    lc, bc = _num(entry.get("cost_usd")), _num(b.get("cost_usd"))
    if lc != bc:
        mism.append("cost_usd")
    ls = entry.get("served_by") if isinstance(entry.get("served_by"), str) else None
    if b.get("served_by") != ls:
        mism.append("served_by")
    _check(checks, "content-match", "Reasons, cost and server match the ledger",
           "fail" if mism else "pass",
           ("differs from the ledger: " + ", ".join(mism)) if mism
           else "reasons, cost_usd and served_by equal the ledger entry")

    led = b.get("ledger")
    if not isinstance(led, dict):
        _check(checks, "ledger-link", "Ledger hashes match the real entry", "fail",
               "bundle has no ledger object binding it to a ledger entry")
    else:
        wrong = []
        if not _eq(led.get("entry_hash"), rec.get("entry_hash")):
            wrong.append("entry_hash")
        if not _eq(led.get("prev_hash"), rec.get("prev_hash")):
            wrong.append("prev_hash")
        if not _eq(b.get("diff_sha256"), entry.get("input_sha256")):
            wrong.append("diff_sha256")
        if not _eq(led.get("input_sha256"), entry.get("input_sha256")):
            wrong.append("ledger.input_sha256")
        if led.get("seq") != rec.get("seq"):
            wrong.append("seq")
        _check(checks, "ledger-link", "Ledger hashes match the real entry",
               "fail" if wrong else "pass",
               ("does not match the ledger entry: " + ", ".join(wrong)) if wrong
               else "entry_hash, prev_hash, diff_sha256 and seq equal the ledger entry")

    detail = verify_detail(read_routes.LEDGER_PATH)
    seq = rec.get("seq")
    broken = detail.get("broken_at_seq")
    if detail["valid"]:
        _check(checks, "ledger-chain", "Ledger hash chain valid up to the entry", "pass",
               f"chain intact across {detail['entries']} entries")
    elif isinstance(broken, int) and isinstance(seq, int) and broken > seq:
        _check(checks, "ledger-chain", "Ledger hash chain valid up to the entry", "warn",
               f"chain intact through seq {seq}; it breaks later at seq {broken}")
    else:
        _check(checks, "ledger-chain", "Ledger hash chain valid up to the entry", "fail",
               f"ledger chain is broken ({detail.get('reason')}) at or before the entry")

    idx = rows.index(rec)
    expected_parent = rows[idx - 1]["entry"].get("evidence_id") if idx > 0 else None
    ok = b.get("parent_evidence_id") == expected_parent
    _check(checks, "parent-link", "Parent link matches the ledger predecessor",
           "pass" if ok else "fail",
           "parent_evidence_id equals the previous decision in the ledger" if ok
           else "parent_evidence_id differs from the ledger predecessor")
    return _finish("decision-bundle", checks, ledger_ran=True)


def _verify_run(ev: dict) -> dict:
    checks: list[dict] = []
    ledger_path = read_routes.LEDGER_PATH
    detail = verify_detail(ledger_path)
    records = read_routes._read_ledger() if detail["valid"] else []
    worm = ev.get("worm") if isinstance(ev.get("worm"), dict) else None

    # structure through the shared validator, pointed at the SERVER ledger so a
    # client-supplied path is never opened.
    if worm is None:
        _check(checks, "structure", "Run evidence structure and self-consistency", "fail",
               "worm object missing or malformed")
    else:
        probe = dict(ev)
        probe["worm"] = dict(worm, path=ledger_path)
        # The ledger is append-only, so a genuine earlier snapshot stays true after later
        # writes. If the claimed head hash is exactly the real entry hash at the claimed
        # position, compare the rest of the evidence against the CURRENT totals of the
        # same snapshot we already hold. Any other claim (wrong head, entries too high,
        # wrong position, broken chain) is left unchanged and fails here and in the
        # dedicated worm-* checks below.
        claimed = worm.get("entries")
        if (detail["valid"] and isinstance(claimed, int) and not isinstance(claimed, bool)
                and 1 <= claimed <= detail["entries"] and len(records) >= claimed
                and _eq(worm.get("head_hash"), records[claimed - 1].get("entry_hash"))):
            probe["worm"]["entries"] = detail["entries"]
            probe["worm"]["head_hash"] = detail["head_hash"]
        good = validate_run_evidence(probe, snapshot=detail)
        _check(checks, "structure", "Run evidence structure and self-consistency",
               "pass" if good else "fail",
               "structure valid and consistent with the live ledger" if good
               else "structure invalid or inconsistent with the live ledger (keys, entries, head_hash, chain_valid or verdict)")

    if worm is None:
        for cid, label in (("worm-path", "WORM path"), ("worm-entries", "Claimed entries"),
                           ("worm-head", "Head hash"), ("chain-valid", "Chain valid")):
            _check(checks, cid, label, "skip", "skipped: no worm object")
    else:
        ok = worm.get("path") == ledger_path
        _check(checks, "worm-path", "WORM path matches the server ledger", "pass" if ok else "fail",
               "worm.path equals the server ledger path" if ok
               else "worm.path is not the server ledger path")
        n = worm.get("entries")
        n_ok = isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= detail["entries"]
        _check(checks, "worm-entries", "Claimed entries do not exceed the ledger",
               "pass" if n_ok else "fail",
               f"claimed entries is within the ledger's {detail['entries']} entries" if n_ok
               else f"claimed entries is invalid or exceeds the ledger's {detail['entries']} entries")
        if n_ok and detail["valid"] and len(records) >= n:
            real = records[n - 1].get("entry_hash")
            ok = _eq(worm.get("head_hash"), real)
            _check(checks, "worm-head", "Head hash equals the ledger entry at that count",
                   "pass" if ok else "fail",
                   "head_hash equals the real entry_hash at that position" if ok
                   else "head_hash does not equal any real ledger hash at the claimed position")
        else:
            _check(checks, "worm-head", "Head hash equals the ledger entry at that count",
                   "fail", "cannot confirm head_hash against the ledger")
        ok = detail["valid"] and worm.get("chain_valid") is True
        _check(checks, "chain-valid", "Ledger hash chain valid", "pass" if ok else "fail",
               "the live ledger chain is intact and the file claims so" if ok
               else "the live ledger chain is invalid, or the file's chain_valid claim is wrong")

    # verdict consistent with own fields
    demo = ev.get("demo")
    actions = {i.get("action") for i in demo if isinstance(i, dict)} if isinstance(demo, list) else set()
    warm = ev.get("warm_ms")
    has_warm = isinstance(warm, int) and not isinstance(warm, bool) and warm >= 0
    expected = "PASS" if (worm and worm.get("chain_valid") is True
                          and {"GREEN", "RED", "SRE"} <= actions and has_warm) else "FAIL"
    ok = ev.get("verdict") == expected
    _check(checks, "verdict-consistent", "Verdict consistent with its own fields",
           "pass" if ok else "fail",
           f"verdict {expected} follows from chain_valid, demo actions and warm_ms" if ok
           else f"claimed verdict does not follow from its fields (expected {expected})")
    _check(checks, "demo-actions", "Demo actions present (GREEN, RED, SRE)",
           "pass" if {"GREEN", "RED", "SRE"} <= actions else "fail",
           "GREEN, RED and SRE all present" if {"GREEN", "RED", "SRE"} <= actions
           else "missing demo actions: " + ", ".join(
               a for a in ("GREEN", "RED", "SRE") if a not in actions))
    populated = bool(ev.get("models")) and bool(ev.get("guards"))
    _check(checks, "evidence-populated", "Models and guards are populated",
           "pass" if populated else "fail",
           "models and guards are non-empty" if populated
           else "models and/or guards are empty (hollow evidence)")
    _check(checks, "run-verdict", "Run evidence verdict is PASS",
           "pass" if ev.get("verdict") == "PASS" else "fail",
           "run verdict is PASS" if ev.get("verdict") == "PASS"
           else "run evidence verdict is not PASS (it honestly reports a failing run)")
    return _finish("run-evidence", checks, ledger_ran=detail["valid"])


@router.post("/v1/verify")
async def verify(request: Request):
    limited = _rate_limited(request)
    if limited:
        return limited
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"detail": "body exceeds 1 MB"})
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BODY_BYTES:
            return JSONResponse(status_code=413, content={"detail": "body exceeds 1 MB"})
    try:
        body = json.loads(bytes(raw).decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError, MemoryError):
        return JSONResponse(status_code=400, content={"detail": "body is not valid JSON"})
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"detail": "body must be a JSON object"})
    if "decision_id" in body or "$schema" in body:
        return _verify_decision(body)
    if "run_id" in body and "worm" in body:
        return _verify_run(body)
    return _finish("unknown", [{
        "id": "kind", "label": "Recognised evidence type", "status": "fail",
        "detail": "not a batongate/v1 decision bundle (decision_id, $schema) nor run evidence (run_id, worm)",
    }], ledger_ran=False)
