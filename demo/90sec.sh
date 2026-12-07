#!/usr/bin/env bash
# BatonGate terminal runner (bash equivalent of the Cockpit beats; the web UI is the main video).
# Gates the REAL diffs in demo/diffs/ against the live API and prints what the API returned.
# Nothing is scripted: if the API is down or a response lacks verdict/evidence_id the script
# exits 2 and shows the fallback message instead of inventing a result.
# Costs about 4 SIE gate runs. Prints no secrets (the API never returns any).
#
#   BASE=http://localhost:8000 bash demo/90sec.sh   # 8000 is the default; set BASE if you moved the API
#   REPLAY_URL=<your recording> bash demo/90sec.sh   # shown only if the live API fails
set -eu
BASE="${BASE:-http://localhost:8000}"
DEMO_DELAY_SECONDS="${DEMO_DELAY_SECONDS:-1}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || { echo "python3 is needed only to JSON-encode the diff files"; exit 2; }

say() { printf '\n### %s\n' "$1"; sleep "$DEMO_DELAY_SECONDS"; }
fallback() {
  printf '%s\n' "Live API unavailable or invalid; no live verdict is being presented."
  if [ -n "${REPLAY_URL:-}" ]; then printf '%s\n' "Open the prepared recording yourself: $REPLAY_URL"
  else printf '%s\n' "No replay source was configured (set REPLAY_URL before presenting)."; fi
  exit 2
}
get_json() { curl --fail-with-body --silent --show-error --max-time 10 "$BASE$1"; }

health="$(get_json /healthz)" || fallback
printf '%s' "$health" | grep -Eq '"loaded"[[:space:]]*:[[:space:]]*true' || {
  echo "API is up but not prewarmed (loaded=false). Run: python scripts/prewarm.py (after every API restart)."; fallback; }

gate_file() {  # beat title, diff file
  payload="$("$PY" -c 'import json,sys; print(json.dumps({"diff": open(sys.argv[1],encoding="utf-8",newline="").read(), "budget_cents": 20}))' "$2")"
  response="$(curl --fail-with-body --silent --show-error --max-time 60 -X POST "$BASE/gate" \
    -H 'Content-Type: application/json' --data-binary "$payload")" || fallback
  printf '%s' "$response" | grep -Eq '"verdict"[[:space:]]*:' || fallback
  printf '%s' "$response" | grep -Eq '"evidence_id"[[:space:]]*:' || fallback
  say "$1"
  printf '%s\n' "API returned (not scripted): $response"
}

gate_file 'GREEN expected: fastapi#16802 (real upstream diff, human test-fix PR)' "$HERE/diffs/fastapi-16802-clean.diff"
gate_file 'RED expected: fastapi#11560 (real upstream diff, empty-credential guard missing)' "$HERE/diffs/fastapi-11560-risky.diff"
gate_file 'YELLOW expected: cart_total change with no test (SYNTHETIC local fixture)' "$HERE/diffs/cart-change.diff"
gate_file 'RED expected: SYNTHETIC / INJECTED replay payload (fake AWS key + symlink, not in upstream)' "$HERE/diffs/INJECTED-synthetic-fastapi-16849-replay.diff"

say 'PROOF: SIE models loaded and newest metering'
printf '%s\n' "$(get_json /v1/models)"
printf '%s\n' "$(get_json /v1/ledger/verify)"
printf '%s\n' "Run 'make verify' for the repository verifier; do not claim matching hashes unless it passes."
