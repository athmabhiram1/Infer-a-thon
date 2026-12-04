#!/usr/bin/env bash
# BatonGate 90-second demo runner. Uses only the checked-in FastAPI contract.
# Every payload below is synthetic/injected replay input, never an upstream PR diff.
set -eu

BASE="${BASE:-http://localhost:8000}"
DEMO_DELAY_SECONDS="${DEMO_DELAY_SECONDS:-1}"
JOB="demo-$(date +%s)"

say() {
  printf '\n### %s\n' "$1"
  sleep "$DEMO_DELAY_SECONDS"
}

fallback() {
  printf '%s\n' "Live API unavailable or invalid; no live verdict is being presented."
  if [ -n "${REPLAY_URL:-}" ]; then
    printf '%s\n' "Open the prepared recording yourself: $REPLAY_URL"
  else
    printf '%s\n' "No replay source was configured (set REPLAY_URL before presenting)."
  fi
  exit 2
}

get_json() {
  curl --fail-with-body --silent --show-error --max-time 10 "$BASE$1"
}

health="$(get_json /healthz)" || fallback
if ! printf '%s' "$health" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'; then
  fallback
fi

gate() {
  beat="$1"
  payload="$2"
  response="$(curl --fail-with-body --silent --show-error --max-time 30 \
    -X POST "$BASE/gate" -H 'Content-Type: application/json' -d "$payload")" || fallback

  if ! printf '%s' "$response" | grep -Eq '"verdict"[[:space:]]*:'; then
    fallback
  fi
  if ! printf '%s' "$response" | grep -Eq '"evidence_id"[[:space:]]*:'; then
    fallback
  fi

  say "$beat"
  printf '%s\n' "API returned (not scripted): $response"
}

gate \
  '0:00 CLEAN CANDIDATE - SYNTHETIC / INJECTED replay payload' \
  '{"diff":"SYNTHETIC / INJECTED replay payload: display-only rename in utils/format.py","budget_cents":20}'

gate \
  '0:15 AUTH GUARD EXERCISE - SYNTHETIC / INJECTED replay payload' \
  '{"diff":"SYNTHETIC / INJECTED replay payload: auth helper lacks an empty-token guard","budget_cents":20}'

gate \
  '0:35 COVERAGE EXERCISE - SYNTHETIC / INJECTED; remediation parked for human review' \
  '{"diff":"SYNTHETIC / INJECTED replay payload: cart_total changed without a covering test","budget_cents":20}'

say "1:15 PROOF - job $JOB"
recent="$(get_json /v1/_debug/recent)" || fallback
printf '%s\n' "Recent API evidence: $recent"
printf '%s\n' "Run make verify for the repository verifier; do not claim matching hashes unless it passes."
