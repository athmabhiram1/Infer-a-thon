"""WORM ledger — append-only hash chain (stdlib only, offline).

Each line of the JSONL file is one entry:
  {"seq": N, "prev_hash": <hex|GENESIS>, "entry": {...}, "entry_hash": <hex>}

entry_hash = sha256(canonical(entry) + prev_hash).
verify() returns True iff the chain is intact (linkage + hashes).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import threading
import time
from contextlib import contextmanager
from collections.abc import Iterator
from typing import TextIO

GENESIS = "GENESIS"
# A writer always ends a record with "\n". A reader that sees a final line without
# one caught an append in flight; it waits this long and re-reads once. A line that
# is still unterminated afterwards is reported as is (so truncation still fails).
_PARTIAL_RETRY_S = 0.05
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _canonical(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _entry_hash(entry: dict, prev_hash: str) -> str:
    h = hashlib.sha256()
    h.update(_canonical(entry))
    h.update(b"\x00")
    h.update(prev_hash.encode())
    return h.hexdigest()


def append(path: str, entry: dict) -> dict:
    """Append one hash-linked record under a process-safe writer lock."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with _exclusive_writer_lock(path):
        return _append_locked(path, entry)


def _append_locked(path: str, entry: dict) -> dict:
    if os.path.exists(path) and not verify(path):
        raise ValueError(f"cannot append to invalid WORM ledger: {path}")
    prev_hash = GENESIS
    seq = 0
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    raise ValueError(f"cannot append to malformed WORM ledger: {path}")
                if not isinstance(rec, dict) or not isinstance(rec.get("entry_hash"), str):
                    raise ValueError(f"cannot append to malformed WORM ledger: {path}")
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
    if os.path.exists(path):
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
    fd = os.open(path, flags, stat.S_IRUSR | stat.S_IWUSR)
    try:
        _write_all(fd, (json.dumps(record, sort_keys=True) + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return record


@contextmanager
def _exclusive_writer_lock(path: str) -> Iterator[None]:
    """Serialize writers in-process and across processes on Windows and POSIX."""
    lock_path = os.path.abspath(path) + ".lock"
    parent = os.path.dirname(lock_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with _LOCKS_GUARD:
        local_lock = _LOCKS.setdefault(lock_path, threading.Lock())

    with local_lock:
        descriptor = os.open(
            lock_path,
            os.O_CREAT | os.O_RDWR,
            stat.S_IRUSR | stat.S_IWUSR,
        )
        try:
            _acquire_os_lock(descriptor)
            try:
                yield
            finally:
                _release_os_lock(descriptor)
        finally:
            os.close(descriptor)


def _acquire_os_lock(descriptor: int) -> None:
    if os.name == "nt":
        import msvcrt

        if os.fstat(descriptor).st_size == 0:
            os.write(descriptor, b"\0")
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
        return
    import fcntl

    fcntl.flock(descriptor, fcntl.LOCK_EX)


def _release_os_lock(descriptor: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(descriptor, fcntl.LOCK_UN)


def _write_all(descriptor: int, content: bytes) -> None:
    remaining = memoryview(content)
    while remaining:
        written = os.write(descriptor, remaining)
        if written <= 0:
            raise OSError("WORM append did not write any bytes")
        remaining = remaining[written:]


def read_stable_text(path: str) -> str:
    """Read the ledger; re-read once if the last line is an unterminated (in-flight) append."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text and not text.endswith("\n"):
        time.sleep(_PARTIAL_RETRY_S)
        with open(path, encoding="utf-8") as f:
            text = f.read()
    return text


def read_records(path: str) -> list[dict]:
    """Parsed ledger records. Only an unterminated, unparsable FINAL line (an append
    still in flight) is skipped; any other malformed line raises ``ValueError``."""
    text = read_stable_text(path)
    lines = text.split("\n")
    records: list[dict] = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                continue
            raise
        if isinstance(rec, dict):
            records.append(rec)
    return records


def head_hash(path: str) -> str | None:
    """Return the verified chain tip, or ``None`` when no valid chain exists."""
    return verify_detail(path)["head_hash"]


def verify(path: str) -> bool:
    """True iff every line links (prev_hash) and hashes (entry_hash) correctly."""
    try:
        return _verify_lines(io.StringIO(read_stable_text(path)))
    except (OSError, UnicodeError):
        return False


def _verify_lines(lines: TextIO) -> bool:
    try:
        prev_hash = GENESIS
        expected_seq = 0
        seen_any = False
        for line in lines:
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
    except (UnicodeError, OSError):
        return False


def verify_detail(path: str) -> dict:
    """Like ``verify`` but report where/why the chain breaks (read-only).

    Returns ``{valid, entries, head_hash, broken_at_seq, reason}``. ``valid`` is
    always identical to ``verify(path)``; a missing/empty/unreadable file is invalid.
    """
    result = {"valid": False, "entries": 0, "head_hash": None,
              "broken_at_seq": None, "reason": None}
    try:
        lines = [ln.strip() for ln in read_stable_text(path).split("\n") if ln.strip()]
    except (OSError, UnicodeError):
        result["reason"] = "ledger unreadable or missing"
        return result
    if not lines:
        result["reason"] = "ledger is empty"
        return result
    prev_hash = GENESIS
    for expected_seq, line in enumerate(lines):
        def broken(reason: str) -> dict:
            result.update(broken_at_seq=expected_seq, reason=reason)
            return result
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            return broken("malformed JSON line")
        if not isinstance(rec, dict):
            return broken("record is not an object")
        if rec.get("seq") != expected_seq:
            return broken("sequence gap or reorder")
        if rec.get("prev_hash") != prev_hash:
            return broken("prev_hash does not match previous entry_hash")
        entry = rec.get("entry")
        if not isinstance(entry, dict):
            return broken("entry missing or not an object")
        if rec.get("entry_hash") != _entry_hash(entry, prev_hash):
            return broken("entry_hash mismatch (entry content altered)")
        prev_hash = rec["entry_hash"]
        result["entries"] = expected_seq + 1
    result.update(valid=True, head_hash=prev_hash)
    return result
