"""Freezer — pin dataset+policy+model+seed digests. `make freeze` / `make verify`.

Offline, no SIE. Manifest pins digests only (never model weights).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None  # type: ignore

SIE_SERVER_IMAGE = "ghcr.io/superlinked/sie-server:latest-cpu-default"
RULES_PATH = "rules.yaml"
POLICIES_PATH = "policies/guard.yaml"
SEED_PATHS = ["tests/vectors_lane1.jsonl", "evals/golden/lane1_golden.jsonl"]
SCHEMA = "freezer/v1"


def digest_manifest(manifest: dict) -> str:
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: str) -> str:
    with open(path, "rb") as f:
        return _sha_bytes(f.read())


def _sdk_version() -> str:
    try:
        from importlib.metadata import version

        return version("sie-sdk")
    except Exception:
        return "unknown"


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        return out if out else "unknown"
    except Exception:
        return "unknown"


def _model_ids(rules_path: str = RULES_PATH) -> list[str]:
    """Model IDs from rules.yaml (single source of truth). Sorted, deduped."""
    if yaml is None:
        return []
    try:
        with open(rules_path) as f:
            rules = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return []
    models = rules.get("models", {}) or {}
    ids = sorted({v for v in models.values() if isinstance(v, str) and v})
    return ids


def _seed_sha(seed_paths: list[str] | None = None) -> str:
    """sha256 over (path-name + file bytes) for each seed file that exists."""
    h = hashlib.sha256()
    for p in seed_paths or SEED_PATHS:
        try:
            with open(p, "rb") as f:
                blob = f.read()
        except FileNotFoundError:
            continue
        h.update(p.encode())
        h.update(b"\x00")
        h.update(blob)
        h.update(b"\x00")
    return h.hexdigest()


def build_manifest() -> dict:
    model_ids = _model_ids()
    try:
        policies_sha = _sha_file(POLICIES_PATH)
    except FileNotFoundError:
        policies_sha = "missing"
    try:
        rules_sha = _sha_file(RULES_PATH)
    except FileNotFoundError:
        rules_sha = "missing"
    body: dict = {
        "schema": SCHEMA,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sie_server_image": SIE_SERVER_IMAGE,
        "image_digest": "sha256:" + _sha_bytes(SIE_SERVER_IMAGE.encode()),
        "models": [
            # Offline: model weight digests are NOT measurable without a
            # pre-warmed SIE server + registry access. Never fabricate them
            # (e.g. sha256 of the ID string). Marked pending-prewarm until a
            # live `scripts/prewarm.py` run pins real digests.
            {"id": mid, "sha256": "pending-prewarm"} for mid in model_ids
        ],
        "sdk_version": _sdk_version(),
        "policies_sha256": policies_sha,
        "rules_sha256": rules_sha,
        "seed_dataset_sha256": _seed_sha(),
        "code_git_sha": _git_sha(),
    }
    body["manifest_digest"] = digest_manifest(body)
    return body


def verify_manifest(path: str) -> bool:
    """True iff the manifest at `path` matches current pinned inputs.

    Fails (False) on: missing/unreadable file, schema mismatch, manifest_digest
    mismatch, policies/rules/seed drift, or model-ID set drift.
    """
    try:
        with open(path) as f:
            manifest = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return False
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        return False
    stored_digest = manifest.get("manifest_digest")
    body = {k: v for k, v in manifest.items() if k != "manifest_digest"}
    if not isinstance(stored_digest, str) or digest_manifest(body) != stored_digest:
        return False  # tampered manifest or drift in a pinned field
    try:
        current_policies = _sha_file(POLICIES_PATH)
    except FileNotFoundError:
        current_policies = "missing"
    try:
        current_rules = _sha_file(RULES_PATH)
    except FileNotFoundError:
        current_rules = "missing"
    if manifest.get("policies_sha256") != current_policies:
        return False
    if manifest.get("rules_sha256") != current_rules:
        return False
    if manifest.get("seed_dataset_sha256") != _seed_sha():
        return False
    current_ids = _model_ids()
    stored_ids = sorted(
        m.get("id", "") for m in manifest.get("models", []) if isinstance(m, dict)
    )
    if stored_ids != current_ids:
        return False
    for m in manifest.get("models", []):
        # Offline truth: only the pending-prewarm marker is valid until a
        # live prewarm pins real weight digests. Anything else is drift/fabrication.
        if m.get("sha256") != "pending-prewarm":
            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze pinned digests to a manifest.")
    parser.add_argument("--out", default="freezer/manifest.json")
    args = parser.parse_args()
    manifest = build_manifest()
    with open(args.out, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")
    print(f"froze {args.out} digest={manifest['manifest_digest']}")


if __name__ == "__main__":
    main()
