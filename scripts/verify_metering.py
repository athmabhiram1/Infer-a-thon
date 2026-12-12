"""Verify metering ledger. Exit 0 iff every line is exactly metered.

Each gate.verdict row in ledger/audit.jsonl must carry:
  served_by in (local, remote, null), cost_usd number, latency_ms number.
Rows written before per-call attribution have no ``model``/``role`` on their
metering calls and still verify; when present they must be non-empty strings.
Prints `METERING EXACT: N/N` (good/total). Offline, no SIE.
"""
from __future__ import annotations

import json
import math
import sys

ALLOWED_SERVED_BY = {"local", "remote", "dedicated", "relay", None}
EXPECTED_GATE_ROWS = 20


def _is_number(v: object) -> bool:
    return (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    )


def check_entry(obj: object) -> str | None:
    """Return None if the entry is exactly metered, else a reason string."""
    if not isinstance(obj, dict):
        return "not-a-json-object"
    if "entry" in obj:
        entry = obj["entry"]
        if not isinstance(entry, dict):
            return "missing WORM entry object"
        obj = entry
    if "served_by" not in obj:
        return "missing served_by"
    if obj["served_by"] not in ALLOWED_SERVED_BY:
        return f"bad served_by: {obj['served_by']!r}"
    if "cost_usd" not in obj:
        return "missing cost_usd"
    if obj["cost_usd"] is not None and (
        not _is_number(obj["cost_usd"]) or obj["cost_usd"] < 0
    ):
        return f"bad cost_usd: {obj['cost_usd']!r}"
    if "latency_ms" not in obj:
        return "missing latency_ms"
    if not _is_number(obj["latency_ms"]) or obj["latency_ms"] < 0:
        return f"bad latency_ms: {obj['latency_ms']!r}"
    metering = obj.get("metering")
    calls = metering.get("calls") if isinstance(metering, dict) else None
    for call in calls if isinstance(calls, list) else []:
        for key in ("model", "role"):
            if isinstance(call, dict) and key in call and not (
                isinstance(call[key], str) and call[key]
            ):
                return f"bad metering call {key}: {call[key]!r}"
    return None


def verify(path: str) -> tuple[int, int, list[str]]:
    """Return (good, total, bad_lines). Missing file -> (0, 0, [reason])."""
    bad: list[str] = []
    total = 0
    try:
        with open(path) as f:
            lines = f.readlines()
    except FileNotFoundError:
        return 0, 0, [f"{path}: file not found"]
    for i, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            total += 1
            bad.append(f"line {i}: invalid json ({e})")
            continue
        entry = obj.get("entry") if isinstance(obj, dict) else None
        if isinstance(entry, dict) and entry.get("action") != "gate.verdict":
            continue
        total += 1
        reason = check_entry(obj)
        if reason is not None:
            bad.append(f"line {i}: {reason}")
    return total - len(bad), total, bad


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "ledger/audit.jsonl"
    good, total, bad = verify(path)
    print(f"METERING EXACT: {good}/{total}")
    if total < EXPECTED_GATE_ROWS:
        print(f"METERING SAMPLE FAIL: need at least {EXPECTED_GATE_ROWS} gate verdicts, found {total}")
    if bad:
        for b in bad:
            print(b)
    sys.exit(0 if total >= EXPECTED_GATE_ROWS and good == total else 1)


if __name__ == "__main__":
    main()
