"""Verify WORM chain.

Exit 0: chain valid. Exit 1: chain broken (tampered, reordered, malformed).
Exit 2: nothing to verify (ledger missing, unreadable or empty). A gate that needs
proof must not treat "no entries" as success, and must not report it as tampering.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.ledger.worm import verify_detail
if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "ledger/audit.jsonl"
    detail = verify_detail(path)
    if detail["valid"]:
        print("CHAIN VALID")
        sys.exit(0)
    if detail["broken_at_seq"] is None:
        print(f"CHAIN UNVERIFIABLE: {detail['reason']} ({path})")
        sys.exit(2)
    print("CHAIN BROKEN")
    sys.exit(1)
