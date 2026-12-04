"""WORM ledger — append-only hash chain (stdlib only, offline).

Each line of the JSONL file is one entry:
  {"seq": N, "prev_hash": <hex|GENESIS>, "entry": {...}, "entry_hash": <hex>}

entry_hash = sha256(canonical(entry) + prev_hash).
verify() returns True iff the chain is intact (linkage + hashes).
"""
from __future__ import annotations

import hashlib
import json
import os

GENESIS = "GENESIS"


def _canonical(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _entry_hash(entry: dict, prev_hash: str) -> str:
    h = hashlib.sha256()
    h.update(_canonical(entry))
    h.update(b"\x00")
    h.update(prev_hash.encode())
    return h.hexdigest()


def append(path: str, entry: dict) -> dict:
    """Append one entry, return the chained record. Creates dirs as needed."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    prev_hash = GENESIS
    seq = 0
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                seq = int(rec.get("seq", seq)) + 1
                prev_hash = rec.get("entry_hash", prev_hash)
    except FileNotFoundError:
        pass
    record = {
        "seq": seq,
        "prev_hash": prev_hash,
        "entry": entry,
        "entry_hash": _entry_hash(entry, prev_hash),
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def verify(path: str) -> bool:
    """True iff every line links (prev_hash) and hashes (entry_hash) correctly."""
    try:
        f = open(path, encoding="utf-8")
    except (FileNotFoundError, OSError):
        return False
    with f:
        prev_hash = GENESIS
        expected_seq = 0
        seen_any = False
        for line in f:
            line = line.strip()
            if not line:
                continue
            seen_any = True
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                return False
            if not isinstance(rec, dict):
                return False
            if rec.get("seq") != expected_seq:
                return False
            if rec.get("prev_hash") != prev_hash:
                return False
            entry = rec.get("entry")
            if not isinstance(entry, dict):
                return False
            if rec.get("entry_hash") != _entry_hash(entry, prev_hash):
                return False
            prev_hash = rec["entry_hash"]
            expected_seq += 1
        return seen_any
