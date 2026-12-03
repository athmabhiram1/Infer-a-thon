"""Sweep guard thresholds 0.1-0.95 on evals/guards/calibration.jsonl.
Writes policies/thresholds.lock.json + calibration-report (curve PNG data).
Per-policy, never one global knob.
"""
# TODO(D3): implement sweep using SIE guard scores; see PLAN.md D3.
if __name__ == "__main__":
    print("TODO(D3): implement per-policy calibration sweep")
