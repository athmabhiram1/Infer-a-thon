"""Freezer — pin dataset+policy+model+seed digests. `make freeze` / `make verify`.

Offline, no SIE. Manifest pins digests only (never model weights).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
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
PENDING = "pending-prewarm"
REV_UNKNOWN = "unknown-not-exposed-by-api"
SRC_LOCAL = "local-image-id"
SRC_REGISTRY = "registry-manifest-list"
_SHA256_REF = re.compile(r"sha256:[0-9a-f]{64}")
_GIT_REV = re.compile(r"[0-9a-f]{40}")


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


def _git_is_ancestor(older: str, newer: str) -> bool:
    """Return whether ``older`` is reachable from ``newer``; errors fail closed."""
    try:
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", older, newer],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _git_changed_paths_between(older: str, newer: str) -> set[str] | None:
    """Return tracked paths changed between revisions, or ``None`` on failure."""
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=ACDMRT", older, newer],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return {
        line.strip().replace("\\", "/")
        for line in result.stdout.splitlines()
        if line.strip()
    }


def _git_worktree_paths() -> set[str] | None:
    """Return all staged, unstaged, and untracked paths; errors fail closed."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain=v1", "--untracked-files=all", "-z"],
            capture_output=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    entries = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    paths: set[str] = set()
    for entry in entries:
        if not entry:
            continue
        if len(entry) >= 4 and entry[2] == " ":
            paths.add(entry[3:].replace("\\", "/"))
        else:
            # The second pathname of a rename/copy record has no XY prefix.
            paths.add(entry.replace("\\", "/"))
    return paths


def _source_revision_matches(stored_revision: object) -> bool:
    """Accept the frozen source or a descendant that changes only its manifest.

    A manifest records the source revision used to build it. Committing that
    manifest creates a new Git revision, so direct equality would make a valid
    checked-in manifest fail immediately. The sole permitted descendant change
    is ``freezer/manifest.json``; any source change fails closed.
    """
    if not isinstance(stored_revision, str) or not re.fullmatch(
        r"[0-9a-f]{40}", stored_revision
    ):
        return False
    worktree_paths = _git_worktree_paths()
    if worktree_paths is None or not worktree_paths.issubset({"freezer/manifest.json"}):
        return False
    current_revision = _git_sha()
    if not re.fullmatch(r"[0-9a-f]{40}", current_revision):
        return False
    if current_revision == stored_revision:
        return True
    if not _git_is_ancestor(stored_revision, current_revision):
        return False
    changed_paths = _git_changed_paths_between(stored_revision, current_revision)
    return changed_paths == {"freezer/manifest.json"}


def _docker_image_digest(image: str = SIE_SERVER_IMAGE) -> str | None:
    """Return the local immutable image ID, or None when the image is unavailable."""
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    digest = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        return None
    return digest


def _registry_image_digest(image: str = SIE_SERVER_IMAGE) -> str | None:
    """Registry manifest-list digest of ``image`` (immutable), else None.

    Uses ``docker buildx imagetools inspect``; returns None when Docker or the
    registry is unreachable (callers then record an explicit pending pin).
    """
    try:
        result = subprocess.run(
            ["docker", "buildx", "imagetools", "inspect", image, "--format", "{{.Manifest.Digest}}"],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    digest = result.stdout.strip()
    if result.returncode != 0 or not _SHA256_REF.fullmatch(digest):
        return None
    return digest
def _resolve_image_pin() -> tuple[str, str]:
    """(digest, source). Local image ID wins (what actually runs); else registry digest."""
    local = _docker_image_digest()
    if local:
        return local, SRC_LOCAL
    registry = _registry_image_digest()
    if registry:
        return registry, SRC_REGISTRY
    return PENDING, PENDING
def _load_dotenv(path: str = ".env") -> None:
    """Fill missing env vars from .env (never printed, never written)."""
    import os
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass
def _model_revisions(ids: list[str]) -> dict[str, str]:
    """Revisions the SIE catalog actually exposes (``list_models()[i]['revision']``).

    Only 40-hex values returned by the live API are used. Anything else, and
    any connection failure, yields no entry (caller records REV_UNKNOWN).
    """
    try:
        import os
        import sys
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if root not in sys.path:  # `python src/freezer/freeze.py` has src/freezer on sys.path
            sys.path.insert(0, root)
        from src.gate.sie_client import make_client
        models = make_client("embed").list_models()
    except Exception:
        return {}
    found: dict[str, str] = {}
    for m in models or []:
        try:
            name, rev = m.get("name"), m.get("revision")
        except AttributeError:
            continue
        if name in ids and isinstance(rev, str) and _GIT_REV.fullmatch(rev):
            found[name] = rev
    return found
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
    revisions = _model_revisions(model_ids)
    image_digest, image_source = _resolve_image_pin()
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
        "image_digest": image_digest,
        "image_digest_source": image_source,
        "models": [
            # Revision = value the SIE catalog (list_models) returned for this
            # model. Never invented: if the API did not expose one, it is
            # explicitly REV_UNKNOWN.
            {"id": mid, "revision": revisions.get(mid, REV_UNKNOWN)} for mid in model_ids
        ],
        "sdk_version": _sdk_version(),
        "policies_sha256": policies_sha,
        "rules_sha256": rules_sha,
        "seed_dataset_sha256": _seed_sha(),
        "code_git_sha": _git_sha(),
    }
    body["manifest_digest"] = digest_manifest(body)
    return body


def verify_manifest(path: str, *, require_complete: bool = False, check_live_revisions: bool = False) -> bool:
    """True iff the manifest at `path` matches current pinned inputs.

    Fails (False) on: missing/unreadable file, schema mismatch, digest
    mismatch, policy/rules/seed/SDK/image drift, or model-ID set drift.
    ``require_complete`` also rejects any explicit pending image/model/SDK pin.
    ``REV_UNKNOWN`` (API exposes no revision) is an explicit, complete answer.
    ``check_live_revisions`` re-reads the live catalog and fails on revision drift.
    """
    try:
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError, UnicodeError):
        return False
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        return False
    stored_digest = manifest.get("manifest_digest")
    body = {k: v for k, v in manifest.items() if k != "manifest_digest"}
    if (
        not isinstance(stored_digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", stored_digest)
        or digest_manifest(body) != stored_digest
    ):
        return False  # tampered manifest or drift in a pinned field
    if manifest.get("sie_server_image") != SIE_SERVER_IMAGE:
        return False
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
    if manifest.get("sdk_version") != _sdk_version():
        return False
    if not _source_revision_matches(manifest.get("code_git_sha")):
        return False
    stored_image = manifest.get("image_digest")
    source = manifest.get("image_digest_source", SRC_LOCAL if stored_image != PENDING else PENDING)
    if source == SRC_REGISTRY:
        if not isinstance(stored_image, str) or not _SHA256_REF.fullmatch(stored_image):
            return False
        if _registry_image_digest() != stored_image:
            return False  # tag moved or registry unreachable: fail closed
    else:
        expected_image_digest = _docker_image_digest() or PENDING
        if stored_image != expected_image_digest:
            return False
    current_ids = _model_ids()
    stored_models = manifest.get("models")
    if not isinstance(stored_models, list):
        return False
    if any(
        not isinstance(model, dict)
        or not isinstance(model.get("id"), str)
        or not model["id"]
        for model in stored_models
    ):
        return False
    stored_ids = sorted(model["id"] for model in stored_models)
    if stored_ids != current_ids:
        return False
    has_pending_model_digest = False
    for model in stored_models:
        revision = model.get("revision")
        if revision is not None:
            if revision == PENDING:
                has_pending_model_digest = True
            elif revision != REV_UNKNOWN and not (
                isinstance(revision, str) and _GIT_REV.fullmatch(revision)
            ):
                return False
            continue
        model_digest = model.get("sha256")  # legacy manifests
        if model_digest == PENDING:
            has_pending_model_digest = True
        elif not isinstance(model_digest, str) or not _SHA256_REF.fullmatch(model_digest):
            return False
    if check_live_revisions:
        live = _model_revisions(stored_ids)
        for model in stored_models:
            pinned = model.get("revision")
            if isinstance(pinned, str) and _GIT_REV.fullmatch(pinned) and live.get(model["id"]) != pinned:
                return False
    is_complete = (
        manifest.get("image_digest") != "pending-prewarm"
        and manifest.get("sdk_version") != "unknown"
        and not has_pending_model_digest
    )
    if require_complete and not is_complete:
        return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze pinned digests to a manifest.")
    parser.add_argument("--out", default="freezer/manifest.json")
    parser.add_argument("--verify", default=None, help="verify an existing manifest without rewriting it")
    parser.add_argument(
        "--check-live-revisions",
        action="store_true",
        help="with --verify: compare pinned model revisions to the live SIE catalog",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="fail when the SIE image, SDK, or model revisions are pending",
    )
    args = parser.parse_args()
    _load_dotenv()
    if args.verify:
        is_valid = verify_manifest(
            args.verify,
            require_complete=args.require_complete,
            check_live_revisions=args.check_live_revisions,
        )
        if not is_valid:
            print("FREEZER FAIL")
        elif args.require_complete:
            print("FREEZER PASS")
        else:
            print("FREEZER INTEGRITY PASS (pending pins are allowed)")
        raise SystemExit(0 if is_valid else 1)
    manifest = build_manifest()
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")
    print(f"froze {args.out} digest={manifest['manifest_digest']}")
    pending = []
    if manifest["image_digest"] == PENDING:
        pending.append("SIE image digest (Docker/registry unreachable)")
    if manifest["sdk_version"] == "unknown":
        pending.append("SDK version")
    pending.extend(
        f"model revision {model['id']}"
        for model in manifest["models"]
        if model.get("revision") == PENDING
    )
    unknown = [m["id"] for m in manifest["models"] if m.get("revision") == REV_UNKNOWN]
    if unknown:
        print(f"revision {REV_UNKNOWN}: {len(unknown)} model(s): " + ", ".join(unknown))
    if pending:
        print("pending pins: " + ", ".join(pending))


if __name__ == "__main__":
    main()
