from __future__ import annotations

import json

from src.freezer import freeze


def write_manifest(path, manifest: dict) -> None:
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_manifest_uses_real_image_id_or_explicit_pending_marker(monkeypatch) -> None:
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: None, raising=False)

    manifest = freeze.build_manifest()

    assert manifest["image_digest"] == "pending-prewarm"


def test_verify_manifest_checks_current_image_sdk_and_source_inputs(tmp_path, monkeypatch) -> None:
    image_digest = "sha256:" + "a" * 64
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda: image_digest, raising=False)
    monkeypatch.setattr(freeze, "_sdk_version", lambda: "0.10.1")
    path = tmp_path / "manifest.json"
    manifest = freeze.build_manifest()
    for model in manifest["models"]:
        model["sha256"] = "sha256:" + "b" * 64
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
    monkeypatch.setattr(freeze, "_git_is_ancestor", lambda older, newer: True)
    monkeypatch.setattr(
        freeze,
        "_git_changed_paths_between",
        lambda older, newer: {"src/gate/router.py"},
    )
    path = tmp_path / "manifest.json"
    write_manifest(path, freeze.build_manifest())

    assert not freeze.verify_manifest(str(path))
