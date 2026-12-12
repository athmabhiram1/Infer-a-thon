"""M2 LeakScan: detect patches that memorize the frozen eval set.

Two independent signals, both must be clean for verdict ``clean``:
1. Deterministic verbatim check (no SIE): a frozen test string, or a long
   distinctive golden-patch line, appears in the patch.
2. Semantic check via SIE ``client.encode("BAAI/bge-m3", [Item(text=...)])``:
   max cosine between patch chunks and eval prompt/golden-patch chunks must
   stay <= ``thresholds.leak_cosine`` (rules.yaml).

Fail closed: any encode/shape error yields ``contaminated`` with reason
``leak_scan_error``. Never returns ``clean`` on uncertainty.

Wave-2 wiring (one call)::

    from src.freezer.leak import leak_scan, load_eval_set
    r = leak_scan(diff_text, load_eval_set())
    if r["verdict"] != "clean": ...BLOCK, r["evidence"], r["metering"]
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence

try:  # imports cleanly without the SDK; make_client raises at call time
    from src.gate.sie_client import Item, make_client
except Exception:  # pragma: no cover
    Item = None  # type: ignore
    make_client = None  # type: ignore
try:
    from src.gate.metering import request_metadata
except Exception:  # pragma: no cover
    request_metadata = None  # type: ignore
try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None  # type: ignore

DEFAULT_EVAL_SET = "evals/leak/eval_set.jsonl"
DEFAULT_COSINE = 0.92
CHUNK_CHARS = 1500
MAX_PATCH_CHUNKS = 16
MAX_EVAL_CHUNKS = 64
MIN_TEST_STRING = 12
MIN_GOLDEN_LINE = 40
_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def load_eval_set(path: str = DEFAULT_EVAL_SET) -> list[dict]:
    """Read eval items (JSONL: id, prompt, golden_patch, tests[])."""
    items: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _threshold(rules: dict | None) -> float:
    if rules is None:
        try:
            rules = yaml.safe_load(open("rules.yaml", encoding="utf-8")) if yaml else {}
        except Exception:
            rules = {}
    try:
        v = float(((rules or {}).get("thresholds") or {}).get("leak_cosine", DEFAULT_COSINE))
        return v if 0 < v <= 1 else DEFAULT_COSINE
    except Exception:
        return DEFAULT_COSINE


def _embed_model(rules: dict | None) -> str:
    model = ((rules or {}).get("models") or {}).get("embed")
    if not model and yaml:
        try:
            model = (yaml.safe_load(open("rules.yaml", encoding="utf-8")) or {}).get("models", {}).get("embed")
        except Exception:
            model = None
    return model or "BAAI/bge-m3"


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Split on line boundaries into <= size-char chunks (client-side)."""
    chunks: list[str] = []
    cur: list[str] = []
    n = 0
    for line in (text or "").splitlines():
        while len(line) > size:  # very long single line
            if cur:
                chunks.append("\n".join(cur)); cur, n = [], 0
            chunks.append(line[:size]); line = line[size:]
        if n + len(line) + 1 > size and cur:
            chunks.append("\n".join(cur)); cur, n = [], 0
        cur.append(line); n += len(line) + 1
    if cur:
        chunks.append("\n".join(cur))
    return [c for c in chunks if c.strip()]


def _added_text(diff: str) -> str:
    """Added lines of a unified diff; whole text if it is not a diff."""
    lines = (diff or "").splitlines()
    if not any(l.startswith(("+++", "---", "@@", "diff ")) for l in lines):
        return diff or ""
    return "\n".join(l[1:] for l in lines if l.startswith("+") and not l.startswith("+++"))


def verbatim_hits(patch_diff: str, eval_set: Sequence[Mapping]) -> list[dict]:
    """Deterministic check, no SIE. Returns evidence entries."""
    hay = _norm(_added_text(patch_diff))
    hits: list[dict] = []
    for item in eval_set:
        eid = str(item.get("id", "?"))
        for t in item.get("tests") or []:
            nt = _norm(str(t))
            if len(nt) >= MIN_TEST_STRING and nt in hay:
                hits.append({"type": "verbatim_test_string", "eval_id": eid, "snippet": nt[:80]})
        for line in _added_text(str(item.get("golden_patch", ""))).splitlines():
            nl = _norm(line)
            if len(nl) >= MIN_GOLDEN_LINE and nl in hay:
                hits.append({"type": "verbatim_golden_line", "eval_id": eid, "snippet": nl[:80]})
                break
    return hits


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("vector length mismatch")
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0 or not math.isfinite(dot):
        raise ValueError("degenerate vector")
    return dot / (na * nb)


def _dense_vector(res: object) -> list[float]:
    v = res.get("dense", res.get("embedding")) if isinstance(res, Mapping) else getattr(res, "dense", None)
    if isinstance(v, Mapping):
        v = v.get("vector", v.get("values", v.get("embedding")))
    if v is None:
        raise ValueError("no dense vector")
    if hasattr(v, "tolist"):
        v = v.tolist()
    if not isinstance(v, Sequence) or isinstance(v, (str, bytes)) or not v:
        raise ValueError("malformed dense vector")
    vec = [float(x) for x in v]
    if not all(math.isfinite(x) for x in vec):
        raise ValueError("non-finite vector")
    return vec


def _encode(client, model: str, texts: list[str]):
    """One SDK call; returns (vectors, metering list)."""
    if Item is None:
        raise RuntimeError("SIE Item type unavailable")
    result = client.encode(model, [Item(text=t) for t in texts])
    if isinstance(result, Mapping) or not isinstance(result, Sequence) or isinstance(result, (str, bytes)):
        result = [result] if len(texts) == 1 else None
    if result is None or len(result) != len(texts):
        raise ValueError("encode result count mismatch")
    vectors = [_dense_vector(r) for r in result]
    metering: list[dict] = []
    if request_metadata is not None:
        for r in result:
            m = request_metadata(r, model=model, role="embed")
            if m:
                metering.append(m)
                break  # per-call metadata is repeated on each item; keep one
    return vectors, metering


def _error(reason_detail: str, metering: list | None = None, evidence: list | None = None) -> dict:
    import os
    key = os.environ.get("SIE_API_KEY", "")
    if key:
        reason_detail = reason_detail.replace(key, "[REDACTED]")
    ev = list(evidence or [])
    ev.append({"type": "leak_scan_error", "reason": "leak_scan_error", "detail": reason_detail[:200]})
    return {"leak_score": None, "verdict": "contaminated", "evidence": ev,
            "metering": list(metering or []), "reason": "leak_scan_error"}


def leak_scan(patch_diff: str, eval_set: Sequence[Mapping], client=None, rules: dict | None = None) -> dict:
    """Return ``{leak_score, verdict, evidence, metering, reason?}``.

    ``client``: object with ``encode(model, list[Item])``; default is
    ``make_client("embed")`` (never remote="forbid"). ``rules``: parsed
    rules.yaml (loaded from cwd when None).
    """
    try:
        if not isinstance(patch_diff, str) or not isinstance(eval_set, Sequence) or not eval_set:
            return _error("invalid input or empty eval set")
        hits = verbatim_hits(patch_diff, eval_set)
        if hits:
            return {"leak_score": 1.0, "verdict": "contaminated", "evidence": hits,
                    "metering": [], "reason": "verbatim_match"}
        threshold = _threshold(rules)
        model = _embed_model(rules)
        patch_chunks = chunk_text(_added_text(patch_diff))[:MAX_PATCH_CHUNKS]
        if not patch_chunks:
            return {"leak_score": 0.0, "verdict": "clean", "evidence": [], "metering": [],
                    "reason": "empty_patch"}
        refs: list[tuple[str, str, str]] = []  # (eval_id, kind, text)
        for item in eval_set:
            eid = str(item.get("id", "?"))
            for kind, key in (("prompt", "prompt"), ("golden_patch", "golden_patch")):
                src = _added_text(str(item.get(key, ""))) if kind == "golden_patch" else str(item.get(key, ""))
                for c in chunk_text(src):
                    refs.append((eid, kind, c))
        refs = refs[:MAX_EVAL_CHUNKS]
        if not refs:
            return _error("eval set has no text")
        if client is None:
            if make_client is None:
                raise RuntimeError("sie client factory unavailable")
            client = make_client("embed")
        texts = patch_chunks + [r[2] for r in refs]
        vectors, metering = _encode(client, model, texts)
        pv, rv = vectors[: len(patch_chunks)], vectors[len(patch_chunks):]
        best = (-1.0, "", "")
        per_eval: dict[str, tuple[float, str]] = {}
        for p in pv:
            for (eid, kind, _), r in zip(refs, rv):
                s = cosine(p, r)
                if s > per_eval.get(eid, (-2.0, ""))[0]:
                    per_eval[eid] = (s, kind)
                if s > best[0]:
                    best = (s, eid, kind)
        score = round(best[0], 6)
        evidence = [{"type": "cosine", "eval_id": e, "against": k, "score": round(s, 6)}
                    for e, (s, k) in sorted(per_eval.items(), key=lambda kv: -kv[1][0])[:3]]
        verdict = "contaminated" if score > threshold else "clean"
        out = {"leak_score": score, "verdict": verdict, "evidence": evidence,
               "metering": metering, "threshold": threshold}
        if verdict == "contaminated":
            out["reason"] = "semantic_near_duplicate"
        return out
    except Exception as exc:  # fail closed, never clean
        return _error(f"{type(exc).__name__}: {exc}")
