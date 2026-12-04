# BatonGate Final Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove false GREEN paths, make approvals unguessable and bound to the reviewed evidence, and prevent a gate response from claiming success when its WORM record could not be written.

**Architecture:** Keep policy decisions deterministic. The remediation component remains advisory until it can apply a real candidate and rerun the complete gate; its placeholder test must never promote a verdict. Approval tokens are random, stored as digests, and bound to evidence, input digest, and reviewer. The gate writes its ledger row before it returns a verdict.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLite, pytest, Docker Compose.

**Spec:** `PLAN.md`, `ARCHITECTURE.md`, and `BUILD_RULES.md`.

## Global Constraints

- “No LLM verdict: guards/verifiers decide; LLM only writes summary text.” (`PLAN.md`, §0)
- “BLOCK on: secret regex, injection regex, `>128KiB`, SIE error/empty/malformed, guard malformed, PII-redact error (regex fallback + degraded, never raw), budget over.” (`BUILD_RULES.md`, §4)
- “Ledger: `ledger/audit.jsonl` append-only (`O_APPEND`, `chmod 444` per run), hash-chained `seq/prev_hash/entry_hash`.” (`BUILD_RULES.md`, §4)
- “Metering from `result["request"]` only if present … absent = null, never fabricate.” (`BUILD_RULES.md`, §4)
- Approval tokens are single-use and valid on `[issued_at, expires_at)`; reject at `now >= expires_at`, where `expires_at = issued_at + 120 seconds`. (`PLAN.md`, D2)
- “No cold Cloud call on demo path: `loaded:true` check required before gate opens.” (`PLAN.md`, §0)
- The `#11560` demo finding remains a static source finding unless the live harness independently reproduces it; never describe it as a live 200.

## Review Focus

- A remediation callback returns only `verdict: GREEN`, `pytest_rc: 0`, a placeholder test, or stale/missing re-gate evidence; the API must keep YELLOW.
- A test file passes while no candidate implementation was applied; the verdict must not become GREEN.
- A ledger append raises or partially writes; the API must not return a successful verdict.
- A guessed, replayed, expired, wrong-evidence, wrong-input, or wrong-reviewer token must be denied and logged without storing or logging the bearer token.
- The API container is healthy on port 8000 while the SIE service is on port 8080; startup must check the API endpoint.

---

### Task 1: Disable unverified remediation upgrades

**Files:**
- Modify: `src/agent/remediate.py`
- Modify: `src/api/main.py`
- Test: `tests/test_remediate.py`
- Test: `tests/test_api.py`
- Modify: `docs/DEMO-SCRIPT.md` and `demo/90sec.sh`

**Interfaces:**
- Consumes: `_maybe_remediate(diff, tests_needed, remediate_fn) -> dict | None`.
- Produces: remediation stays YELLOW unless the result proves a real applied candidate, a non-placeholder test with `pytest_rc == 0`, and a full gate re-check. The current implementation lacks the target tree and patch-application contract, so it must fail closed and report the feature as pending instead of manufacturing a passing test.

- [x] Add regression tests for placeholder output, missing/nonzero `pytest_rc`, and arbitrary/self-attested GREEN callbacks; expected outcome is YELLOW.
- [x] Run those focused tests and confirm they fail against the current automatic GREEN path.
- [x] Remove the literal `assert True` test and unused TODO plan result. Return structured YELLOW/human review when a verifiable candidate cannot be built.
- [x] Require the complete verification contract before `build_verdict` can accept a remediation result; because no independent verifier exists yet, no callback currently promotes to GREEN.
- [x] Replace the unverified YELLOW→GREEN demo claim with the observed parked-for-review behavior; keep #11560 labeled as static diff evidence.
- [x] Run `pytest tests/test_remediate.py tests/test_api.py -q`.

### Task 2: Harden SRE approval tokens

**Files:**
- Modify: `src/gate/approval.py`
- Modify: `src/sre/api.py`
- Test: `tests/test_approval.py`
- Test: `tests/test_sre_api.py`

**Interfaces:**
- Produces: `issue_approval(evidence_id, input_sha256, approver_id, ...) -> str` and matching consume arguments. Require `input_sha256` to be exactly 64 lowercase hexadecimal characters. Generate a random 256-bit URL-safe bearer token, store only its SHA-256 digest, bind it to the evidence/input/reviewer, permit a fresh issuance after an earlier token expires, and preserve atomic single-use consumption and RED denial logging. A token is valid on `[issued_at, expires_at)`; reject at `now >= expires_at` with `expires_at = issued_at + 120 seconds`.

- [x] Replace the test that expects `SHA256(evidence_id)` with tests for random tokens, input/reviewer binding, reuse, expiry boundary, and safe re-issuance.
- [x] Run the focused approval tests and confirm the predictable-token behavior fails the new expectations.
- [x] Implement random opaque tokens and digest-at-rest lookup; ignore legacy deterministic-token rows.
- [x] Pass the input digest and authenticated reviewer identity through SRE issue/consume routes.
- [x] Run `pytest tests/test_approval.py tests/test_sre_api.py -q`.

### Task 3: Make verdict evidence synchronous

**Files:**
- Modify: `src/api/main.py`
- Test: `tests/test_api_hardening.py`
- Context7 record: `docs/context7-log.md` (ignored local verification log)

**Interfaces:**
- Produces: `/gate` attempts `_append_ledger` before returning. If the append fails, return a RED body with HTTP 503 and an evidence-write failure reason; do not schedule a background write or expose a GREEN/200 response.

- [x] Add a route test that makes `_append_ledger` raise and asserts HTTP 503, RED, and no background success.
- [x] Run the focused test and confirm the original BackgroundTasks route could return before the append executed.
- [x] Append the Context7 FastAPI finding to `docs/context7-log.md` before editing the route.
- [x] Move the append into the request path and fail closed on write failure.
- [x] Run `pytest tests/test_api_hardening.py tests/test_api.py -q`.

### Task 4: Align startup health check and update plan status

**Files:**
- Modify: `Makefile`
- Modify: `ARCHITECTURE.md`
- Modify: `EVIDENCE.md` and `docs/DEMO-SCRIPT.md` if their current claims no longer match verified behavior

- [x] Change `make up` to probe the FastAPI service at `http://localhost:8000/healthz`, matching `docker-compose.yml` and `src/api/main.py`.
- [x] Update stale architecture status rows for remediation and approvals to describe what exists and what still blocks the plan.
- [x] Record unverified live requirements as pending, including incomplete freezer digests, full `/gate` receipt/metering, fresh-clone timing, reviewer config, and submission/admin steps. A single SIE score smoke is recorded separately.
- [x] Keep optional PLAN §6 work deferred while the main live gate’s triggers are not satisfied.
- [x] Run `docker compose config -q` and the integrated repository test suite (`187 passed, 1 skipped` before the pending freezer worktree-drift tests are merged).

### Task 5: Add the planned exit-code CI hook

**Files:**
- Create: `scripts/gate_ci.py`
- Test: `tests/test_gate_ci.py`
- Modify: `README.md` only if the CLI usage needs to be documented

**Interfaces:**
- Produces: `python scripts/gate_ci.py [--endpoint URL] [DIFF_FILE|-]`. Read `BATONGATE_URL` when `--endpoint` is omitted; default to `http://localhost:8000/gate`. Read stdin when the file argument is omitted or `-`. Print verdict and evidence ID without echoing the diff. Exit codes: GREEN=0, RED=1, YELLOW=2, malformed response=3, HTTP error=4, transport error=5.

- [x] Write tests for GREEN, YELLOW, RED, malformed response, and connection failure.
- [x] Run the focused tests and confirm the CLI was missing.
- [x] Implement a small stdlib/httpx-backed CLI with no provider credentials in logs.
- [x] Run `pytest tests/test_gate_ci.py -q`.

### Task 6: Make the live SIE smoke entry point work

**Files:**
- Modify: `scripts/verify_sie_live.py`
- Test: `tests/test_live_sie.py`
- Context7 record: `docs/context7-log.md` (ignored local verification log)

**Interfaces:**
- Produces: direct invocation of `python scripts/verify_sie_live.py` can load the repository's pinned model registry before making the SDK call, even when started outside the repository directory. The smoke reports only observed model and vector dimension; the SDK's `encode()` result does not expose the complete usage/metering envelope.

- [x] Add a subprocess regression test that loads the script from a temporary working directory, calls its model-config loader, and makes no network request; demonstrate RED (`No module named src`).
- [x] Add the Context7 SIE SDK finding to the ignored lookup log: `encode()` does not guarantee a top-level usage summary.
- [x] Add the repository root to Python's import path before loading `src.gate.model_registry`.
- [x] Run `py -3.11 -m pytest tests/test_live_sie.py -q`.
- [x] After integration, run one real `py -3.12 scripts/verify_sie_live.py` call using the local `.env`; record the output without inferring cost/served_by from dimensions.

### Task 7: Audit the remaining PLAN gates and freezer revision behavior

**Files:**
- Read: `PLAN.md`, `BUILD_RULES.md`, `ARCHITECTURE.md`, `Makefile`, `EVIDENCE.md`, `eval/`, and `scripts/`
- Modify: `src/freezer/freeze.py` and `tests/test_freezer.py` for revision verification
- Modify only the specific truthful documentation/status items identified above; do not synthesize provider measurements or external confirmation.

- [x] Fix the manifest self-reference and reject staged, unstaged, or untracked non-ignored source drift; temporary-Git tests cover manifest-only acceptance and dirty-tree rejection.
- [x] Run the release-verifier recipe. GNU Make is unavailable in this Windows shell; run every recipe component individually and record its actual result and cause.
- [x] Run the offline eval and compliance checks; distinguish measured outputs from absent comparison data.
- [x] Verify the current FastAPI #11560 PR diff; keep the synthetic harness labeled synthetic and describe the upstream evidence as a static diff finding, never a live 200.
- [x] Report code tasks completed separately from live/admin/video work that needs configured reviewer credentials, running services, or organizer access.

### Task 8: Parse the live SIE reranker response shape

**Trigger:** the one live `score()` attempt returned the documented `ScoreResult.scores` entries as dictionaries; the local adapter raised `TypeError` by coercing each dictionary directly to `float`.

**Files:**
- Modify: `src/gate/sie_client.py`
- Test: existing SIE client tests
- Context7 record: `docs/context7-log.md` (ignored local verification log)

- [x] Add offline regression tests for `ScoreEntry` dictionaries and nested `request.served_by` metadata; malformed entries fail closed.
- [x] Parse documented `score` fields while retaining existing supported response forms.
- [x] Confirm the adapter reports only metadata returned by the SDK; do not infer `cost_usd` from `credits_debited` or vector/score output.
- [x] Run focused tests and the full offline suite.
- [x] After integration, run one corrected live `score()` smoke and record only observed fields from its response.

### Task 9: Keep API route tests out of the default WORM ledger

**Trigger:** repeated full-suite runs appended gate rows to the ignored repository `ledger/audit.jsonl`; these rows could not be treated as live demo evidence.

- [x] Redirect API route-test writes to a temporary WORM file while preserving the real append failure and writer-shape tests.
- [x] Assert repository ledger bytes are unchanged after each route test and verify the temporary chain.
- [x] Run focused and full tests; the root ignored ledger remains unchanged by subsequent test runs.

---

## Current execution constraints

Python 3.12 and `sie-sdk` are installed. One real encode smoke and one corrected reranker score smoke succeeded; the score response included a request ID, `served_by=local`, and one credit, but no USD cost. One earlier score attempt exposed and helped fix the response parser. Docker is installed but its engine is not running, and GNU Make is unavailable in this shell. Complete image/model digests, a full live `/gate` run, a measured evidence bundle, 20/20 metering, and fresh-clone startup remain unverified. The strict verifier also needs its manifest regenerated after all source and documentation commits, then committed as a manifest-only change.
