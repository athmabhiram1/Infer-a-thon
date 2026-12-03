"""Check evidence.json. Exit 0 iff PASS."""
import json
import sys
from src.ledger.evidence import validate

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "evidence/evidence.json"
    with open(path) as f:
        ev = json.load(f)
    ok = validate(ev)
    print("EVIDENCE PASS" if ok else "EVIDENCE FAIL")
    sys.exit(0 if ok else 1)
