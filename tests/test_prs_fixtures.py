"""PR fixtures: manifest integrity, valid diffs, honest labels, YELLOW cart scenario."""
import hashlib
import json
import os
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")
from agent import sandbox  # noqa: E402

BASE = os.path.join("fixtures", "prs")
with open(os.path.join(BASE, "manifest.json"), encoding="utf-8") as _fh:
    MANIFEST = json.load(_fh)


def _read(fx):
    with open(os.path.join(BASE, fx["file"]), "rb") as fh:
        return fh.read()


def test_manifest_hashes_sizes_and_limit():
    for fx in MANIFEST["fixtures"]:
        raw = _read(fx)
        assert hashlib.sha256(raw).hexdigest() == fx["sha256"], fx["file"]
        assert len(raw) == fx["bytes"] < 128 * 1024


def test_every_fixture_parses_as_unified_diff_except_the_injected_symlink():
    for fx in MANIFEST["fixtures"]:
        text = _read(fx).decode("utf-8")
        if fx["provenance"] == "synthetic":
            try:
                sandbox.parse_patch(text)
                raise AssertionError("injected symlink must be rejected")
            except sandbox.PatchError as exc:
                assert "symlink" in str(exc)
        else:
            assert sandbox.parse_patch(text), fx["file"]


def test_upstream_fixtures_have_url_and_synthetic_ones_are_labeled():
    names = {fx["file"] for fx in MANIFEST["fixtures"]}
    assert {"fastapi-16802-clean.diff", "fastapi-11560-risky.diff"} <= names
    for fx in MANIFEST["fixtures"]:
        if fx["provenance"] == "upstream":
            assert fx["source_url"].startswith("https://github.com/fastapi/fastapi/pull/")
        if fx["provenance"] == "synthetic":
            assert "INJECTED" in fx["file"]
            head = _read(fx).decode("utf-8")[:600].upper()
            assert "INJECTED" in head or "SYNTHETIC" in head
    assert MANIFEST["fetch_date"]


def test_trimmed_flag_matches_upstream_size():
    for fx in MANIFEST["fixtures"]:
        if fx.get("upstream_bytes"):
            assert fx["trimmed"] == (fx["upstream_bytes"] > fx["bytes"])


def test_cart_change_without_test_is_yellow_through_real_path():
    from src.api.main import build_verdict
    with open(os.path.join("fixtures", "cart", "change.diff"), encoding="utf-8") as fh:
        diff = fh.read()
    patches = sandbox.parse_patch(diff)
    assert [p.path for p in patches] == ["cart.py"]  # no test file added
    res = build_verdict(diff, sie_results={"guard_label": "safe"}, remediate_fn=None)
    assert res["verdict"] == "YELLOW"
