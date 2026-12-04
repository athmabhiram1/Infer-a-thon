"""Verify WORM chain. Exit 0 iff valid."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ledger.worm import verify

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "ledger/audit.jsonl"
    ok = verify(path)
    print("CHAIN VALID" if ok else "CHAIN BROKEN")
    sys.exit(0 if ok else 1)
