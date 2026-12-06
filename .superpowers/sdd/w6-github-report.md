# W6 github PR gating report (lane/backend-live)

Commit 235f7022: `src/api/github_pr.py` (new), `main.py`, `read_routes.py`, `narrate.py`, `pipeline_extras.py`, `tests/test_github_pr.py`, `docs/API-CONTRACT.md`, `docker-compose.yml`, `.env.example`.

## Tests
`pytest tests -q`: 612 passed, 2 skipped (118 in test_github_pr.py; no network).

## Live (container backend-live-api-1, port 8001, after rebuild + prewarm)
- POST /v1/github/pr fastapi/fastapi#16802: 200, 3852 diff bytes, state merged, head_sha f8f82831...; second call `cached:true`; rate_limit headers present (limit 60).
- `https://github.com.evil.com/o/r/pull/1`: 400 invalid_url (no GitHub call).
- fastapi/fastapi#999999999: 404 not_found.
- POST /gate `{"pr_url": ...16802}` (once): GREEN, `source` present; ledger row seq 59 carries source; GET /v1/decisions/{id} returns source; /v1/ledger/verify valid (60 entries).
- GitHub API calls used: 3.

## Notes
- Cache is keyed owner/repo/number (lowercase) and stores head_sha; hits skip both GitHub calls, so a force-push is not seen for up to 5 minutes.
- Metadata and diff are two requests, so head_sha may differ from the diff if the PR is pushed in between (unlikely, documented as limitation).
- /gate with pr_url shares the 20/min local limiter with POST /v1/github/pr.
- `why` ordering: causes first (budget/metering veto now prepended), informational codes (pii_redacted, lockfile_hunks_elided, router codes) after. Narrator reasons = blocking only; informational passed as `informational_codes` and labelled in the prompt.
- Fixed `.env.example`, where `BATONGATE_NAMESPACE=default` was fused to the next comment line.
- GITHUB_TOKEN is not set in this environment (unauthenticated path verified only).
