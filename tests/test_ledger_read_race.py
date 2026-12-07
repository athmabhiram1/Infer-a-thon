"""Ledger readers must not report a false failure while another request appends,
and must still fail on real corruption or truncation."""
from __future__ import annotations

import json
import threading
import time

from src.ledger import worm


def _fill(path: str, n: int) -> None:
    for i in range(n):
        worm.append(path, {"action": "gate.verdict", "evidence_id": f"ev_{i:04d}", "verdict": "GREEN"})


def test_readers_stay_valid_while_a_writer_appends(tmp_path):
    path = str(tmp_path / "audit.jsonl")
    _fill(path, 5)
    stop = threading.Event()
    errors: list[str] = []

    def writer() -> None:
        i = 100
        while not stop.is_set():
            worm.append(path, {"action": "gate.verdict", "evidence_id": f"ev_{i:04d}", "verdict": "GREEN"})
            i += 1
            time.sleep(0.001)

    t = threading.Thread(target=writer)
    t.start()
    try:
        deadline = time.monotonic() + 1.5
        reads = 0
        while time.monotonic() < deadline:
            snap = worm.verify_detail(path)
            reads += 1
            if not snap["valid"]:
                errors.append(f"invalid snapshot: {snap}")
                break
            if snap["head_hash"] is None or snap["entries"] < 5:
                errors.append(f"inconsistent snapshot: {snap}")
                break
            if not worm.verify(path):
                errors.append("verify() false while appending")
                break
    finally:
        stop.set()
        t.join()
    assert not errors, errors
    assert reads > 20
    assert worm.verify(path)


def test_snapshot_fields_are_consistent_with_each_other(tmp_path):
    path = str(tmp_path / "audit.jsonl")
    _fill(path, 7)
    snap = worm.verify_detail(path)
    assert snap["valid"] and snap["entries"] == 7
    assert snap["head_hash"] == worm.head_hash(path)
    assert len(worm.read_records(path)) == 7


def test_persistent_truncated_last_line_still_fails(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(str(path), 4)
    raw = path.read_bytes()
    path.chmod(0o644)
    path.write_bytes(raw[:-15])  # cut the final record: no trailing newline, bad JSON
    assert worm.verify(str(path)) is False
    assert worm.verify_detail(str(path))["valid"] is False


def test_edit_in_the_middle_still_fails(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(str(path), 5)
    lines = path.read_text(encoding="utf-8").split("\n")
    rec = json.loads(lines[2])
    rec["entry"]["verdict"] = "RED"
    lines[2] = json.dumps(rec, sort_keys=True)
    path.chmod(0o644)
    path.write_text("\n".join(lines), encoding="utf-8")
    detail = worm.verify_detail(str(path))
    assert detail["valid"] is False and detail["broken_at_seq"] is not None
    assert worm.verify(str(path)) is False


def test_malformed_middle_line_raises_in_read_records(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(str(path), 3)
    lines = path.read_text(encoding="utf-8").split("\n")
    lines[1] = "{not json"
    path.chmod(0o644)
    path.write_text("\n".join(lines), encoding="utf-8")
    try:
        worm.read_records(str(path))
    except ValueError:
        return
    raise AssertionError("a malformed non-final line must not be skipped")


def test_run_evidence_counts_and_head_agree_under_concurrent_appends(tmp_path):
    """build_run_evidence read validity, entry count and head in separate passes, so an
    append between passes made `entries` and `head_hash` describe different ledger states
    (Verify then failed on the head-hash check). They must come from one snapshot."""
    from src.ledger.evidence import build_run_evidence

    path = str(tmp_path / "audit.jsonl")
    _fill(path, 3)
    stop = threading.Event()

    def writer() -> None:
        i = 1000
        while not stop.is_set():
            worm.append(path, {"action": "gate.verdict", "evidence_id": f"ev_{i}", "verdict": "RED"})
            i += 1

    t = threading.Thread(target=writer)
    t.start()
    bad: list[str] = []
    try:
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and not bad:
            ev = build_run_evidence(run_id="r", sie_server={}, models=[], guards=[],
                                    metering_sample=None, worm_path=path,
                                    demo=[{"action": "GREEN"}, {"action": "RED"}, {"action": "SRE"}],
                                    warm_ms=1)
            w = ev["worm"]
            records = []
            with open(path, encoding="utf-8") as fh:
                for ln in fh.read().split("\n")[:-1]:
                    if ln.strip():
                        records.append(json.loads(ln))
            if w["chain_valid"] and w["entries"] > 0:
                expected = records[w["entries"] - 1]["entry_hash"]
                if w["head_hash"] != expected:
                    bad.append(f"entries={w['entries']} head does not match entry #{w['entries']}")
    finally:
        stop.set()
        t.join()
    assert not bad, bad
