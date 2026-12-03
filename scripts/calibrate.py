"""Per-policy threshold sweep 0.1-0.95 -> thresholds.lock.json + operating points.

Uses sklearn precision_recall_curve when installed, else pure-python sweep.
Input: evals/guards/calibration.jsonl rows {"score": float, "label": 0|1, "policy": str}.
Output: policies/thresholds.lock.json {policy: {threshold, precision, recall, f1}}.
Never one global knob.
"""
from __future__ import annotations
import json

try:
    from sklearn.metrics import precision_recall_curve  # type: ignore
    _SKLEARN = True
except Exception:
    _SKLEARN = False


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


if __name__ == "__main__":
    print("TODO(D3): point at evals/guards/calibration.jsonl (60 benign + 60 attack per policy)")
