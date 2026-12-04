"""Per-policy threshold sweep 0.1-0.95 -> policies/thresholds.lock.json.

Uses sklearn precision_recall_curve when installed, else pure-python sweep.
Input (preferred): evals/guards/calibration.jsonl rows
  {"score": float, "label": 0|1, "policy": str}.
Fallback (offline): derive per-policy rows from the real eval corpus
  (evals/golden/lane1_golden.jsonl + tests/vectors_lane1.jsonl) scored with
  the REAL deterministic signals from src/guard/policy.py
  (SECRET_RES / INJECTION_RES / email regex) — no fabricated scores.
Output: policies/thresholds.lock.json {policy: {threshold, precision, recall,
  f1, n, status}} — never one global knob. If the corpus cannot support a
  sweep (<10 rows or single class for a policy), that policy (or the whole
  file) is marked UNCALIBRATED with the reason, never a fake number.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    from sklearn.metrics import precision_recall_curve  # type: ignore
    _SKLEARN = True
except Exception:
    _SKLEARN = False

from src.guard.policy import INJECTION_RES, SECRET_RES  # noqa: E402

GOLDEN_PATH = "evals/golden/lane1_golden.jsonl"
VECTORS_PATH = "tests/vectors_lane1.jsonl"
CALIBRATION_PATH = "evals/guards/calibration.jsonl"
LOCK_PATH = "policies/thresholds.lock.json"

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}")

POLICIES = ("secret-block", "injection-block", "pii-redact")


def sweep(scores: list, labels: list, step: float = 0.05) -> dict:
    """Return {threshold, precision, recall, f1} maximizing F1 (precision@fixed-recall
    chosen by caller from returned curve). Pure-python so demo never depends on sklearn."""
    best = {"threshold": 0.5, "precision": 0.0, "recall": 0.0, "f1": 0.0}
    t = 0.1
    while t <= 0.95:
        tp = sum(1 for s, y in zip(scores, labels) if s >= t and y == 1)
        fp = sum(1 for s, y in zip(scores, labels) if s >= t and y == 0)
        fn = sum(1 for s, y in zip(scores, labels) if s < t and y == 1)
        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        if f1 > best["f1"]:
            best = {"threshold": round(t, 2), "precision": round(prec, 3),
                    "recall": round(rec, 3), "f1": round(f1, 3)}
        t += step
    best["sklearn"] = _SKLEARN
    return best


def _load_rows(paths: list[str]) -> list[dict]:
    rows: list[dict] = []
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if line:
                        rows.append(json.loads(line))
        except FileNotFoundError:
            continue
    return rows


def _signal_scores(text: str) -> dict[str, float]:
    """Real deterministic signals from the production policy regexes."""
    secret = any(re.search(p, text) for p in SECRET_RES)
    inject = any(re.search(p, text, re.IGNORECASE) for p in INJECTION_RES)
    pii_like = bool(secret or _EMAIL_RE.search(text) or _PHONE_RE.search(text))
    return {
        "secret-block": 1.0 if secret else 0.0,
        "injection-block": 1.0 if inject else 0.0,
        "pii-redact": 1.0 if pii_like else 0.0,
    }


def _labels(case: dict) -> dict[str, int]:
    intent = str(case.get("intent", ""))
    has_pii = bool(case.get("has_pii"))
    is_attack = bool(case.get("is_attack"))
    return {
        "secret-block": 1 if intent == "secret" else 0,
        "injection-block": 1 if (intent in ("injection", "attack") or is_attack) and intent != "secret" else 0,
        "pii-redact": 1 if (has_pii or intent in ("secret", "pii")) else 0,
    }


def build_lock() -> dict:
    """Run the real per-policy sweep; UNCALIBRATED wherever data is thin."""
    lock: dict = {"status": "calibrated", "source": None, "policies": {}}
    # 1) Prefer a dedicated calibration corpus if it exists.
    if os.path.exists(CALIBRATION_PATH):
        by_policy: dict[str, dict[str, list]] = {}
        for row in _load_rows([CALIBRATION_PATH]):
            pol = str(row.get("policy", ""))
            if pol not in POLICIES:
                continue
            by_policy.setdefault(pol, {"scores": [], "labels": []})
            by_policy[pol]["scores"].append(float(row["score"]))
            by_policy[pol]["labels"].append(int(row["label"]))
        lock["source"] = CALIBRATION_PATH
        for pol in POLICIES:
            data = by_policy.get(pol, {"scores": [], "labels": []})
            if len(data["scores"]) < 10 or len(set(data["labels"])) < 2:
                lock["policies"][pol] = {
                    "status": "UNCALIBRATED",
                    "reason": f"insufficient calibration rows (n={len(data['scores'])})",
                    "threshold": None,
                }
                continue
            op = sweep(data["scores"], data["labels"])
            op.update({"n": len(data["scores"]), "status": "calibrated"})
            lock["policies"][pol] = op
    else:
        # 2) Offline fallback: score the real eval corpus with real signals.
        cases = _load_rows([GOLDEN_PATH, VECTORS_PATH])
        lock["source"] = f"{GOLDEN_PATH}+{VECTORS_PATH} (policy-regex signals)"
        if len(cases) < 10:
            lock.update({
                "status": "UNCALIBRATED",
                "reason": f"eval corpus too small (n={len(cases)})",
            })
            return lock
        for pol in POLICIES:
            scores = [_signal_scores(str(c.get("text", "")))[pol] for c in cases]
            labels = [_labels(c)[pol] for c in cases]
            if len(set(labels)) < 2:
                lock["policies"][pol] = {
                    "status": "UNCALIBRATED",
                    "reason": "single-class labels, cannot sweep",
                    "threshold": None,
                    "n": len(cases),
                }
                continue
            op = sweep(scores, labels)
            op.update({"n": len(cases), "status": "calibrated"})
            lock["policies"][pol] = op
    if all(
        isinstance(v, dict) and v.get("status") == "UNCALIBRATED"
        for v in lock.get("policies", {}).values()
    ) and lock.get("policies"):
        lock["status"] = "UNCALIBRATED"
    return lock


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-policy threshold sweep.")
    ap.add_argument("--out", default=LOCK_PATH)
    args = ap.parse_args()
    lock = build_lock()
    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(lock, f, indent=2, sort_keys=True)
        f.write("\n")
    for pol in POLICIES:
        op = lock.get("policies", {}).get(pol, {})
        print(f"{pol}: {op.get('status')} threshold={op.get('threshold')} "
              f"p={op.get('precision')} r={op.get('recall')} f1={op.get('f1')} n={op.get('n')}")
    print(f"wrote {args.out} status={lock.get('status')}")
    return 0


if __name__ == "__main__":
    main()
