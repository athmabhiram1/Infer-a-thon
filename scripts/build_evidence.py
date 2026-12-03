"""Build evidence bundle. `python scripts/build_evidence.py --worm ledger/audit.jsonl --out evidence/evidence.json`."""
import argparse
import json
import uuid
from src.ledger.evidence import build_stub

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worm", default="ledger/audit.jsonl")
    ap.add_argument("--out", default="evidence/evidence.json")
    args = ap.parse_args()
    ev = build_stub(str(uuid.uuid4()))
    ev["worm"]["path"] = args.worm
    with open(args.out, "w") as f:
        json.dump(ev, f, indent=2)
    print(f"wrote {args.out}")
