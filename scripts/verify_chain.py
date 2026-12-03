"""Verify WORM chain. Exit 0 iff valid."""
import sys
from src.ledger.worm import verify

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "ledger/audit.jsonl"
    ok = verify(path)
    print("CHAIN VALID" if ok else "CHAIN BROKEN")
    sys.exit(0 if ok else 1)
