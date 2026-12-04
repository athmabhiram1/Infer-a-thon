# BatonGate D2 Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan. Tasks use test-first cycles and respect `BUILD_RULES.md` ownership.

**Goal:** Finish the remaining D2 core work in the approved BatonGate plan: fail-closed freeze/leak handling, auditable API/evidence flow, SRE absent-backend analysis and approval, a real SIE smoke path, and truthful demo assets.

**Architecture:** Keep deterministic Python as the verdict authority. Reuse the existing SIE adapter and WORM/evidence seams. The SRE analyzer remains a pure Python module; its API adapter is isolated under `src/sre/` and included by `src/api/main.py`. Each documented lane has exclusive ownership. The root agent owns the SRE/approval and real-SIE smoke paths, plus final integration.

**Tech Stack:** Python, FastAPI, Pydantic, PyYAML, SQLite/JSONL, `sie-sdk`, pytest, existing Makefile.

**Approved design authority:** `BUILD_RULES.md` > `ARCHITECTURE.md` > `PLAN.md`. The user directed implementation against these files; no parallel design is introduced.

## File ownership and work units

| Work unit | Owner | Files | Deliverable |
|---|---|---|---|
| Lane 1: freeze/leak | Agent 1 | `configs/lane1_thresholds.yaml`, `src/gate/freeze_leak.py`, `tests/test_router.py`, `tests/test_freeze_leak.py` | Replace the placeholder with the specified fail-closed behavior and focused tests. Preserve router behavior and pinned model IDs. |
| Lane 2: API/evidence | Agent 2 | `src/guard/policy.py`, `src/ledger/worm.py`, `src/ledger/evidence.py`, `src/api/main.py`, `ui/cockpit.html`, `Makefile`, `scripts/prewarm.py`, `scripts/demo.py`, `scripts/verify_chain.py`, `scripts/build_evidence.py`, `tests/test_api.py`, `tests/test_evidence.py` | Complete measured evidence/API signals, model readiness honesty, routing/approval headers, and working verification entrypoints. |
| Lane 3: demo/eval | Agent 3 | `demo/90sec.sh`, `EVIDENCE.md`, `docs/DEMO-SCRIPT.md`, `docs/RUBRIC-MAP.md`, `evals/golden/`, `freezer/manifest.json`, `tests/test_demo_assets.py` | Make the demo match verified upstream facts and current code; label injected payloads and illustrative values. |
| SRE + approvals | Root | `src/sre/**`, `src/gate/approval.py`, `tests/test_sre_dangling.py`, `tests/test_approval.py`, `tests/test_sre_api.py`, `fixtures/webhooks/**`, `fixtures/inventory/**`, `fixtures/desired-state.yaml`, `fixtures/audit-tail.jsonl`, `evals/sre/**` | Pure deterministic webhook/backend/cert analysis, single-use approval state, synthetic fixture corpus, and isolated SRE API router. |
| Live SIE smoke + integration | Root | `scripts/verify_sie_live.py`, `tests/test_live_sie.py`, `docs/context7-log.md`, this plan, final integration-only edits | Use `Item` in the real encode smoke call, protect credentials in diagnostics, record exact live outcome if credentials/network permit, and reconcile final checks. |

No worker edits another work unit's files. Agent 2 may register the root-owned SRE router in `src/api/main.py`; root must not edit that file while Agent 2 is working. If a cross-file integration is needed, Agent 2 owns the registration and Agent 2/root agree on the router import before code changes.

## Tasks

### Task 1 — Freeze/leak gate (Agent 1)

1. Read the existing schema, SIE adapter, guard policy, and current freeze/router tests.
2. Add focused failing tests for secret detection, safe input behavior, malformed/failed SIE results, and redaction/no-raw-forwarding behavior required by `BUILD_RULES.md`.
3. Run the focused tests and confirm the failures are caused by the placeholder behavior.
4. Implement the smallest adapter-backed change consistent with the pinned SIE API and deterministic veto contract. Keep missing or malformed model output fail-closed.
5. Run focused tests, then the existing gate/router tests. Report commands and results.

### Task 2 — API and evidence (Agent 2)

1. Inspect current API, evidence, WORM, policy, scripts, and tests. Keep actual absent metering as `null`/unknown; do not turn missing data into a measured zero.
2. Add failing tests for each API/evidence behavior before implementation. Validate request shape and the response/header contract. Confirm WORM append/verify and evidence schema/tamper/parent behavior.
3. Implement the minimal changes needed for the `BUILD_RULES.md` evidence schema, fail-closed verifier, API headers, readiness reporting, and usable Make targets. SRE route registration is an agreed integration point only.
4. Keep the existing no-network test seam; do not introduce a live model call in the API request path.
5. Run focused API/evidence tests and the repository verification target after the lane is complete.

### Task 3 — Demo/eval evidence (Agent 3)

1. Check the already fetched FastAPI PR facts and the current demo/eval fixtures; do not claim facts not represented in local verified sources.
2. Add or update assertions/fixture checks first for labels that distinguish upstream content from injected replay payloads and illustrative numbers.
3. Rewrite only claims contradicted by evidence; retain the empty-Bearer wording that explicitly says no live 200 is claimed.
4. Make the 90-second runner consume supported API inputs and show a fallback only when the live service is unavailable. No fabricated success output.
5. Run the focused eval/script checks and report every changed claim with its evidence source.

### Task 4 — SRE analyzer and approval (Root)

1. Add tests first for healthy backend, missing Service, no ready EndpointSlice address, `Fail` versus `Ignore`, malformed YAML, certificate validity/SAN/expiry, namespace exclusions, and virtual resources. Use deterministic fixture time and synthetic certificates/data.
2. Run the new tests to confirm expected failures against the absent module.
3. Implement a pure Python analyzer that follows the exact join and outcome rules in `ARCHITECTURE.md`; parse errors return RED. No Kubernetes dependency or network access.
4. Add tests first for approval evidence binding, expiry at 120 seconds, reuse denial, and denial logging; then implement the smallest single-use token store compatible with the spec.
5. Add the SRE API router under `src/sre/`; use Pydantic request models and Context7-verified FastAPI patterns. Return findings and dry-run suggestions only; no cluster mutations.
6. Add at least 20 independent SRE trap cases/fixtures. Ensure case results are deterministic.

### Task 5 — Real SIE smoke and integration (Root)

1. Add a unit test for the live smoke helper using a fake `SIEClient`/`Item` to verify the official `client.encode(model, Item(text=...))` call shape and that exceptions do not print the API key.
2. Confirm the test fails on the current raw-dict call shape.
3. Update `scripts/verify_sie_live.py` minimally; never emit credentials or response headers. Keep the successful result factual (actual dimensions/call result only).
4. Run offline tests first. Then, if the local key exists, perform one live Serverless encode smoke call and record exact success/failure without copying any secret. The script may spend the user's SIE credits for that single smoke request, which the user authorized by requesting live SIE wiring and noting working credits.
5. Review agent diffs against file ownership and the source docs. Run `make verify` and the relevant pytest suite; report unrelated baseline failures by name. Do not push or delete branches/worktrees.

## Decisions and rulings

- **Ruling:** Existing design documents are the approved design because the user explicitly directed implementation according to them. This avoids redundant design churn; the cost if wrong is a mismatch with the user's intended scope, visible in this plan and reversible.
- **Ruling:** SRE API changes live in a new `src/sre/` router, with only router registration in `src/api/main.py`. This preserves the documented ownership boundary; the cost if wrong is a small integration adjustment.
- **Ruling:** Evidence fields absent from SDK responses remain unknown/null. This follows the no-fabrication contract; the cost is that a live demo can show incomplete cost/routing evidence until the provider returns it.
- **Ruling:** No publishing, pushing, stale-worktree deletion, or WhatsApp/email action is included. These are outside the code implementation and some are irreversible or external side effects.
