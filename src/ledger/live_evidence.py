"""Run evidence built from the live ledger + prewarm receipt (shared by API and CLI).

Wraps ``collect_run_evidence``; never fabricates. Missing/invalid sources produce a
FAIL document with human-readable ``notes`` instead of invented values.
"""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from .evidence import (
    EvidenceSourceError,
    build_run_evidence,
    collect_run_evidence,
)
from .worm import head_hash

SERVERLESS_URL = "https://api.superlinked.com"


def sie_base_url() -> str | None:
    """Configured SIE endpoint reduced to scheme://host[:port]. Never credentials/path/key."""
    raw = os.environ.get("SIE_BASE_URL")
    if not raw:
        if os.environ.get("SIE_API_KEY"):
            raw = SERVERLESS_URL  # SDK default when only an API key is configured
        else:
            return None
    try:
        parts = urlsplit(raw)
        if not parts.hostname:
            return None
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme or 'http'}://{parts.hostname}{port}"
    except ValueError:
        return None


def collect_live_run_evidence(
    *,
    worm_path: str = "ledger/audit.jsonl",
    prewarm_path: str = "logs/prewarm.json",
    prewarm_detail_path: str | None = None,
    manifest_path: str = "freezer/manifest.json",
    run_id: str | None = None,
) -> dict:
    head = head_hash(worm_path)
    rid = run_id or (f"live-{head[:12]}" if head else "live-unavailable")
    detail = prewarm_detail_path or os.path.join(
        os.path.dirname(prewarm_path) or ".", "prewarm_detail.json"
    )
    base_url = sie_base_url()
    notes: list[str] = []
    try:
        ev = collect_run_evidence(
            run_id=rid, worm_path=worm_path, prewarm_path=prewarm_path,
            prewarm_detail_path=detail, manifest_path=manifest_path, base_url=base_url,
        )
    except EvidenceSourceError as exc:
        notes.append(str(exc))
        ev = build_run_evidence(
            run_id=rid,
            sie_server={"base_url": base_url, "reachable": None},
            models=[], guards=[], metering_sample=None,
            worm_path=worm_path, demo=[], warm_ms=None,
        )
    ev["sie_server"]["mode"] = (
        "explicit" if os.environ.get("SIE_BASE_URL")
        else "serverless" if os.environ.get("SIE_API_KEY") else "local-default"
    )
    if ev["warm_ms"] is None:
        notes.append(f"prewarm receipt missing or invalid at {prewarm_path}: warm_ms is null")
    if not ev["models"]:
        notes.append("no models observed: prewarm receipt absent or lists none")
    # Guard decisions actually seen in the ledger: verdict counts per guard model.
    counts: dict[str, int] = {}
    for item in ev["demo"]:
        if item.get("ledger_action") == "gate.verdict":
            counts[item["action"]] = counts.get(item["action"], 0) + 1
    for guard in ev["guards"]:
        guard["ledger_verdicts"] = dict(counts)
    if ev["verdict"] != "PASS":
        actions = {item.get("action") for item in ev["demo"]}
        for needed in ("GREEN", "RED", "SRE"):
            if needed not in actions:
                notes.append(f"no {needed} entry in the ledger (required demo action)")
        if not ev["worm"]["chain_valid"]:
            notes.append("ledger chain is invalid or unreadable")
    if notes:
        ev["notes"] = notes
    return ev
