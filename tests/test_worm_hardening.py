from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import pytest

from src.ledger.worm import append, verify


def _append_from_process(args: tuple[str, int]) -> int:
    path, value = args
    return append(path, {"action": "concurrent", "value": value})["seq"]


def test_append_refuses_to_extend_a_tampered_chain(tmp_path) -> None:
    ledger = tmp_path / "audit.jsonl"
    append(str(ledger), {"verdict": "GREEN"})
    record = json.loads(ledger.read_text(encoding="utf-8"))
    record["entry"]["verdict"] = "RED"
    ledger.chmod(0o600)
    ledger.write_text(json.dumps(record) + "\n", encoding="utf-8")
    tampered = ledger.read_bytes()

    with pytest.raises(ValueError, match="invalid WORM ledger"):
        append(str(ledger), {"verdict": "GREEN"})

    assert ledger.read_bytes() == tampered
    assert verify(str(ledger)) is False


def test_concurrent_process_appends_keep_one_valid_sequence(tmp_path) -> None:
    path = str(tmp_path / "concurrent.jsonl")
    work = [(path, value) for value in range(12)]

    with ProcessPoolExecutor(max_workers=4) as executor:
        sequences = list(executor.map(_append_from_process, work))

    assert sorted(sequences) == list(range(12))
    assert verify(path)
    with open(path, encoding="utf-8") as ledger:
        rows = [json.loads(line) for line in ledger]
    assert [row["seq"] for row in rows] == list(range(12))


def test_invalid_utf8_ledger_fails_verification_closed(tmp_path) -> None:
    path = tmp_path / "invalid-utf8.jsonl"
    path.write_bytes(b"\xff\xfe\n")

    assert verify(str(path)) is False
