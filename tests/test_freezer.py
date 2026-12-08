from __future__ import annotations

import json
import subprocess

from src.freezer import freeze


import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Freezer unit tests never touch Docker registries or the SIE catalog."""
    monkeypatch.setattr(freeze, "_registry_image_digest", lambda *a, **k: None)
    monkeypatch.setattr(freeze, "_model_revisions", lambda ids: {})
    # Pin the SDK version so results don't depend on whether sie-sdk is
    # installed in the interpreter running pytest (tests may override).
    monkeypatch.setattr(freeze, "_sdk_version", lambda: "0.11.6")


def write_manifest(path, manifest: dict) -> None:
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def simulate_clean_worktree(monkeypatch) -> None:
    """Keep manifest unit tests independent from this checkout's pending edits."""
    monkeypatch.setattr(freeze, "_git_worktree_paths", lambda: set())


def test_manifest_uses_real_image_id_or_explicit_pending_marker(monkeypatch) -> None:
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: None, raising=False)

    manifest = freeze.build_manifest()

    assert manifest["image_digest"] == "pending-prewarm"


def test_verify_manifest_checks_current_image_sdk_and_source_inputs(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    image_digest = "sha256:" + "a" * 64
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: image_digest, raising=False)
    monkeypatch.setattr(freeze, "_sdk_version", lambda: "0.10.1")
    path = tmp_path / "manifest.json"
    manifest = freeze.build_manifest()
    for model in manifest["models"]:
        model["revision"] = "b" * 40
    manifest["manifest_digest"] = freeze.digest_manifest(
        {key: value for key, value in manifest.items() if key != "manifest_digest"}
    )
    write_manifest(path, manifest)

    assert freeze.verify_manifest(str(path), require_complete=True)

    tampered = dict(manifest)
    tampered["sdk_version"] = "unverified-version"
    tampered["manifest_digest"] = freeze.digest_manifest(
        {key: value for key, value in tampered.items() if key != "manifest_digest"}
    )
    write_manifest(path, tampered)

    assert not freeze.verify_manifest(str(path), require_complete=True)


def test_verify_manifest_rejects_image_drift_even_with_recomputed_manifest_hash(
    tmp_path, monkeypatch
) -> None:
    simulate_clean_worktree(monkeypatch)
    image_digest = "sha256:" + "a" * 64
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: image_digest, raising=False)
    path = tmp_path / "manifest.json"
    manifest = freeze.build_manifest()
    manifest["image_digest"] = "sha256:" + "b" * 64
    manifest["manifest_digest"] = freeze.digest_manifest(
        {key: value for key, value in manifest.items() if key != "manifest_digest"}
    )
    write_manifest(path, manifest)

    assert not freeze.verify_manifest(str(path), require_complete=True)


def test_complete_verification_rejects_explicit_pending_pins(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: None, raising=False)
    path = tmp_path / "manifest.json"
    write_manifest(path, freeze.build_manifest())

    assert freeze.verify_manifest(str(path))
    assert not freeze.verify_manifest(str(path), require_complete=True)


def test_verify_manifest_accepts_a_manifest_only_commit_after_the_frozen_source(
    tmp_path, monkeypatch
) -> None:
    """A tracked manifest must survive the commit that adds only itself."""
    source_revision = "a" * 40
    manifest_revision = "b" * 40
    revisions = iter((source_revision, manifest_revision))
    monkeypatch.setattr(freeze, "_git_sha", lambda: next(revisions))
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_git_is_ancestor", lambda older, newer: True)
    monkeypatch.setattr(
        freeze,
        "_git_changed_paths_between",
        lambda older, newer: {"freezer/manifest.json"},
        raising=False,
    )
    path = tmp_path / "manifest.json"
    write_manifest(path, freeze.build_manifest())

    assert freeze.verify_manifest(str(path))


def test_verify_manifest_rejects_a_source_change_after_the_frozen_source(
    tmp_path, monkeypatch
) -> None:
    source_revision = "a" * 40
    changed_revision = "c" * 40
    revisions = iter((source_revision, changed_revision))
    monkeypatch.setattr(freeze, "_git_sha", lambda: next(revisions))
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_git_is_ancestor", lambda older, newer: True)
    monkeypatch.setattr(
        freeze,
        "_git_changed_paths_between",
        lambda older, newer: {"src/gate/router.py"},
    )
    path = tmp_path / "manifest.json"
    write_manifest(path, freeze.build_manifest())

    assert not freeze.verify_manifest(str(path))


def test_source_revision_allows_only_the_manifest_commit(tmp_path, monkeypatch) -> None:
    """Exercise the Git ancestry check against a real temporary repository."""
    repository = tmp_path / "repository"
    repository.mkdir()
    _git(repository, "init")
    _git(repository, "config", "user.email", "test@example.invalid")
    _git(repository, "config", "user.name", "BatonGate test")

    source_file = repository / "src" / "gate.py"
    source_file.parent.mkdir()
    source_file.write_text("SOURCE_REVISION = 1\n", encoding="utf-8")
    _git(repository, "add", "src/gate.py")
    _git(repository, "commit", "-m", "freeze source")
    source_revision = _git(repository, "rev-parse", "HEAD").stdout.strip()

    manifest_file = repository / "freezer" / "manifest.json"
    manifest_file.parent.mkdir()
    manifest_file.write_text("{}\n", encoding="utf-8")
    _git(repository, "add", "freezer/manifest.json")
    _git(repository, "commit", "-m", "add frozen manifest")

    monkeypatch.chdir(repository)
    assert freeze._source_revision_matches(source_revision)

    source_file.write_text("SOURCE_REVISION = 2\n", encoding="utf-8")
    _git(repository, "add", "src/gate.py")
    _git(repository, "commit", "-m", "change source")

    assert not freeze._source_revision_matches(source_revision)


def test_source_revision_rejects_dirty_source_worktrees(tmp_path, monkeypatch) -> None:
    """Only the in-progress tracked manifest may differ from the frozen tree."""
    repository = tmp_path / "repository"
    repository.mkdir()
    _git(repository, "init")
    _git(repository, "config", "user.email", "test@example.invalid")
    _git(repository, "config", "user.name", "BatonGate test")

    source_file = repository / "src" / "gate.py"
    source_file.parent.mkdir()
    source_file.write_text("SOURCE_REVISION = 1\n", encoding="utf-8")
    manifest_file = repository / "freezer" / "manifest.json"
    manifest_file.parent.mkdir()
    manifest_file.write_text("{}\n", encoding="utf-8")
    _git(repository, "add", "src/gate.py", "freezer/manifest.json")
    _git(repository, "commit", "-m", "freeze source")
    source_revision = _git(repository, "rev-parse", "HEAD").stdout.strip()

    monkeypatch.chdir(repository)
    assert freeze._source_revision_matches(source_revision)

    source_file.write_text("SOURCE_REVISION = 2\n", encoding="utf-8")
    assert not freeze._source_revision_matches(source_revision)

    _git(repository, "add", "src/gate.py")
    assert not freeze._source_revision_matches(source_revision)

    source_file.write_text("SOURCE_REVISION = 1\n", encoding="utf-8")
    _git(repository, "add", "src/gate.py")
    untracked_source = repository / "src" / "untracked.py"
    untracked_source.write_text("UNTRACKED = True\n", encoding="utf-8")
    assert not freeze._source_revision_matches(source_revision)

    untracked_source.unlink()
    manifest_file.write_text('{"generated": true}\n', encoding="utf-8")
    assert freeze._source_revision_matches(source_revision)


def _git(repository, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repository,
        capture_output=True,
        check=True,
        text=True,
    )


def _rewrite(path, manifest) -> None:
    manifest["manifest_digest"] = freeze.digest_manifest(
        {k: v for k, v in manifest.items() if k != "manifest_digest"}
    )
    write_manifest(path, manifest)


def test_registry_digest_is_recorded_when_image_not_local(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    digest = "sha256:" + "c" * 64
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: None)
    monkeypatch.setattr(freeze, "_registry_image_digest", lambda *a, **k: digest)
    manifest = freeze.build_manifest()
    assert manifest["image_digest"] == digest
    assert manifest["image_digest_source"] == "registry-manifest-list"
    path = tmp_path / "m.json"
    write_manifest(path, manifest)
    assert freeze.verify_manifest(str(path), require_complete=True)
    monkeypatch.setattr(freeze, "_registry_image_digest", lambda *a, **k: "sha256:" + "d" * 64)
    assert not freeze.verify_manifest(str(path)), "moved tag must fail"
    monkeypatch.setattr(freeze, "_registry_image_digest", lambda *a, **k: None)
    assert not freeze.verify_manifest(str(path)), "unreachable registry fails closed"


def test_models_record_api_revisions_or_explicit_unknown(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: "sha256:" + "a" * 64)
    monkeypatch.setattr(freeze, "_model_revisions", lambda ids: {"BAAI/bge-m3": "5" * 40})
    manifest = freeze.build_manifest()
    by_id = {m["id"]: m["revision"] for m in manifest["models"]}
    assert by_id["BAAI/bge-m3"] == "5" * 40
    assert all(v == "unknown-not-exposed-by-api" for k, v in by_id.items() if k != "BAAI/bge-m3")
    assert "pending-prewarm" not in json.dumps(manifest)
    path = tmp_path / "m.json"
    write_manifest(path, manifest)
    assert freeze.verify_manifest(str(path), require_complete=True)
    # live drift check
    monkeypatch.setattr(freeze, "_model_revisions", lambda ids: {"BAAI/bge-m3": "6" * 40})
    assert freeze.verify_manifest(str(path))
    assert not freeze.verify_manifest(str(path), check_live_revisions=True)


def test_invalid_or_pending_revision_handling(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: "sha256:" + "a" * 64)
    path = tmp_path / "m.json"
    manifest = freeze.build_manifest()
    manifest["models"][0]["revision"] = "not-a-sha"
    _rewrite(path, manifest)
    assert not freeze.verify_manifest(str(path))
    manifest["models"][0]["revision"] = "pending-prewarm"
    _rewrite(path, manifest)
    assert freeze.verify_manifest(str(path))
    assert not freeze.verify_manifest(str(path), require_complete=True)


def test_real_image_ref_drift_still_fails(tmp_path, monkeypatch) -> None:
    simulate_clean_worktree(monkeypatch)
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: "sha256:" + "a" * 64)
    path = tmp_path / "m.json"
    write_manifest(path, freeze.build_manifest())
    assert freeze.verify_manifest(str(path), require_complete=True)
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: "sha256:" + "e" * 64)
    assert not freeze.verify_manifest(str(path))
