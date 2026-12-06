"""Lane-C tests: manifest stability/drift + metering verifier. Offline, no SIE."""
import importlib.util
import json
import os
import sys

import pytest

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from freezer import freeze  # noqa: E402
from freezer.freeze import build_manifest, digest_manifest, verify_manifest  # noqa: E402
from scripts.verify_metering import verify as verify_ledger  # noqa: E402


@pytest.fixture(autouse=True)
def _offline_freezer(monkeypatch):
    """No docker/registry/SIE catalog calls: build_manifest was spending ~40 s
    on subprocess timeouts and a live list_models() connect/retry."""
    monkeypatch.setattr(freeze, "_docker_image_digest", lambda *a, **k: None)
    monkeypatch.setattr(freeze, "_registry_image_digest", lambda *a, **k: None)
    monkeypatch.setattr(freeze, "_model_revisions", lambda ids: {})


def _load_eval_lane1():
    path = os.path.join("eval", "eval_lane1.py")
    spec = importlib.util.spec_from_file_location("eval_lane1_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_manifest(tmp_path, manifest) -> str:
    p = os.path.join(str(tmp_path), "manifest.json")
    with open(p, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    return p


def test_digest_stable_across_identical_inputs():
    m = {"models": ["BAAI/bge-m3"], "policies_sha256": "abc"}
    assert digest_manifest(m) == digest_manifest(dict(m))
    assert digest_manifest(m) != digest_manifest({**m, "policies_sha256": "tampered"})


def test_manifest_roundtrip_verifies(tmp_path, monkeypatch):
    monkeypatch.setattr(freeze, "_git_worktree_paths", lambda: set())
    path = _write_manifest(tmp_path, build_manifest())
    assert verify_manifest(path) is True


def test_manifest_drift_detected_on_tamper(tmp_path, monkeypatch):
    monkeypatch.setattr(freeze, "_git_worktree_paths", lambda: set())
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


def test_eval_runs_offline_with_precision_recall():
    """Eval runner executes the real golden corpus through route+freeze+guard."""
    mod = _load_eval_lane1()
    cases = mod.load_vectors() + mod.ensure_golden()
    assert len(cases) >= 30, f"golden corpus too small: {len(cases)}"
    report = mod.evaluate(cases)
    assert report["n"] >= 30
    for key in ("precision", "recall", "router_precision", "pii_recall",
                "jailbreak_block_rate", "guard_attack_block_rate"):
        assert key in report, f"missing metric {key}"
        assert 0.0 <= report[key] <= 1.0
    # every case flowed through all three stages
    for row in report["cases"]:
        assert "route" in row and "freeze_action" in row and "guard_action" in row


def test_eval_report_writes_json(tmp_path):
    mod = _load_eval_lane1()
    out = os.path.join(str(tmp_path), "report_lane1.json")
    cases = mod.load_vectors() + mod.ensure_golden()
    report = mod.evaluate(cases)
    with open(out, "w") as f:
        json.dump(report, f, indent=2, sort_keys=True)
    with open(out) as f:
        loaded = json.load(f)
    assert loaded["n"] == report["n"]
    assert "precision" in loaded and "recall" in loaded


def test_eval_no_write_does_not_change_report(tmp_path, monkeypatch, capsys):
    mod = _load_eval_lane1()
    output = os.path.join(str(tmp_path), "must-not-exist.json")
    monkeypatch.setattr(
        sys,
        "argv",
        ["eval_lane1.py", "--out", output, "--no-write"],
    )

    mod.main()

    assert not os.path.exists(output)
    assert "eval n=" in capsys.readouterr().out
