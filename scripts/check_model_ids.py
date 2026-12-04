"""Assert every rules.yaml model ID exists on the live Serverless catalog.

Usage: python scripts/check_model_ids.py [catalog.json]
Exit 0 iff all pinned IDs resolve. Run at build start and after any catalog change.
Source of truth for IDs: rules.yaml (Serverless-safe set, verified 2026-12-04).
"""
import json
import re
import sys
import yaml

CATALOG = sys.argv[1] if len(sys.argv) > 1 else "evals/sie_models_live.json"
WANT = yaml.safe_load(open("rules.yaml"))["models"]
# Local-only alternates are allowed to be absent from Serverless.
OPTIONAL = {"rerank_local_alt", "classify_local_alt"}

raw = open(CATALOG, encoding="utf-8").read()
try:
    ids = [m["id"] for m in json.loads(raw)["data"]]
except Exception:
    ids = re.findall(r'"id":"([^"]+)"', raw)

missing, failed = [], []
for key, want in WANT.items():
    if key in OPTIONAL:
        status = "OK  (local-alt, may be absent)" if any(want.lower() in i.lower() for i in ids) else "SKIP (local-alt, absent as expected)"
        print(status, key, "->", want)
        continue
    hit = [i for i in ids if want.lower() in i.lower()]
    if hit:
        print("OK  ", key, "->", hit[0])
    else:
        print("MISS", key, "->", want)
        missing.append((key, want))

print(f"{len(WANT) - len(missing)}/{len(WANT)} pinned IDs resolve on Serverless")
sys.exit(1 if missing else 0)
