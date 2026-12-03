"""Lane-C tests: manifest stability/drift + metering verifier. Offline, no SIE."""
import json
import os
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from freezer.freeze import build_manifest, digest_manifest, verify_manifest  # noqa: E402
from scripts.verify_metering import verify as verify_ledger  # noqa: E402


def _write_manifest(tmp_path, manifest) -> str:
    p = os.path.join(str(tmp_path), "manifest.json")
    with open(p, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    return p


def test_digest_stable_across_identical_inputs():
    m = {"models": ["BAAI/bge-m3"], "policies_sha256": "abc"}
    assert digest_manifest(m) == digest_manifest(dict(m))
    assert digest_manifest(m) != digest_manifest({**m, "policies_sha256": "tampered"})


def test_manifest_roundtrip_verifies(tmp_path):
    path = _write_manifest(tmp_path, build_manifest())
    assert verify_manifest(path) is True


def test_manifest_drift_detected_on_tamper(tmp_path):
    manifest = build_manifest()
    path = _write_manifest(tmp_path, manifest)
    assert verify_manifest(path) is True
    tampered = dict(manifest)
    tampered["policies_sha256"] = "0" * 64
    _write_manifest(tmp_path, tampered)
    assert verify_manifest(path) is False


def test_manifest_model_drift_detected(tmp_path):
    manifest = build_manifest()
    models = [dict(m) for m in manifest["models"]]
    models.append({"id": "evil/model", "sha256": "0" * 64})
    manifest["models"] = models
    path = _write_manifest(tmp_path, manifest)
    # digest no longer matches body -> drift
    assert verify_manifest(path) is False


def test_manifest_missing_file_fails(tmp_path):
    assert verify_manifest(os.path.join(str(tmp_path), "nope.json")) is False


def _write_ledger(tmp_path, lines) -> str:
    p = os.path.join(str(tmp_path), "ledger.jsonl")
    with open(p, "w") as f:
        for obj in lines:
            f.write((obj if isinstance(obj, str) else json.dumps(obj)) + "\n")
    return p


def test_metering_passes_good_ledger(tmp_path):
    path = _write_ledger(
        tmp_path,
        [
            {"served_by": "local", "cost_usd": 0.001, "latency_ms": 12},
            {"served_by": "remote", "cost_usd": 0, "latency_ms": 230.5},
            {"served_by": None, "cost_usd": 0.0, "latency_ms": 0},
        ],
    )
    good, total, bad = verify_ledger(path)
    assert (good, total, bad) == (3, 3, [])


def test_metering_fails_bad_ledger(tmp_path):
    path = _write_ledger(
        tmp_path,
        [
            {"served_by": "local", "cost_usd": 0.001, "latency_ms": 12},
            {"served_by": "cloud", "cost_usd": 0.001, "latency_ms": 12},
            {"served_by": "local", "latency_ms": 12},
            {"served_by": "remote", "cost_usd": "free", "latency_ms": 5},
            "not json at all {{{",
        ],
    )
    good, total, bad = verify_ledger(path)
    assert total == 5 and good == 1 and len(bad) == 4
