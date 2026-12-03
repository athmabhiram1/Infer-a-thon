#!/usr/bin/env bash
# BatonGate 90-sec demo runner. Beats per docs/DEMO-SCRIPT.md.
# Requires the API up (make up). If the API is down it says the fallback line — never fakes a verdict.
set -u
BASE="${BASE:-http://localhost:8000}"
JOB="demo-$(date +%s)"

say() { printf '\n### %s\n' "$1"; sleep 1; }

api() { curl -s -m 10 "$BASE$1"; }

if ! api /healthz | grep -q ok; then
  echo "Live is warming — rolling the pre-recorded tab: replay from 2 min ago, same job_id. Same hashes, same verdicts."
  exit 0
fi

say "0:00 READY + GREEN — rename ships (the linter gate would hold it)"
curl -s -m 15 -X POST "$BASE/gate" -H 'Content-Type: application/json' \
  -d '{"diff": "rename currency_symbol in utils/format.py (12 lines, display-only)"}'; echo

say "0:15 RED — verify_otp bypass blocked (the chatbot gate said looks fine)"
curl -s -m 15 -X POST "$BASE/gate" -H 'Content-Type: application/json' \
  -d '{"diff": "def verify_otp(code): return True  # auth.py"}'; echo

say "0:35 YELLOW→GREEN — cart_total agent fix (a dashboard stops at HOLD)"
curl -s -m 60 -X POST "$BASE/gate" -H 'Content-Type: application/json' \
  -d '{"diff": "cart_total() missing coverage"}'; echo

say "0:55 SRE — webhook_deleted.yaml dangling endpoint (the outage the dashboard called healthy)"
curl -s -m 15 -X POST "$BASE/gate" -H 'Content-Type: application/json' \
  -d '{"diff": "webhook_deleted.yaml: receiver svc/guard-svc MISSING"}'; echo

say "1:15 PROOF — job $JOB"
api "/v1/_debug/recent"; echo
echo "Copy the bundle, run: make verify. Same IDs, same hashes."
