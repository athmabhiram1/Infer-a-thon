# BatonGate â€” SIE-native deterministic PR policy gate + explainer (Track 2)

*Every merge is a handoff. BatonGate checks the baton before it passes.*

Workflow: a reviewer opens a pull request on a large real-world repository (the demo diffs come from fastapi/fastapi, stored under `fixtures/prs/` with URL, fetch date and sha256 in `fixtures/prs/manifest.json`); today they eyeball the diff, guess the blast radius, and hope CI catches what they missed. BatonGate does that triage deterministically instead.
Input: a unified PR diff, via `POST /gate`.
Action: returns GREEN / YELLOW / RED with reasons, route hints, and observed provider metering when available. Missing measurements remain unknown. Remediation and SRE routes are bounded, dry-run-first flows.
Proof: `make verify` checks the freezer, evidence, WORM chain, metering rows, lane eval, and full offline test suite. It stays red until the pending items in `BUILD_STATUS.md` are done. Demo claims must be backed by the live API response or a labeled synthetic replay.

Superlinked has permission to republish this project as an example.

`diff-in â†’ GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
SIE supplies model signals; deterministic Python decides. An LLM may narrate but never decides. Fail-closed.

- Track: Infer-a-Thon Track 2 (Agentic Engineering: reviewing pull requests)
- Build: Dec 3â€“7 sprint Â· Submit by Dec 7 Â· Mentor Dec 12 Â· Top-5 Dec 14â€“15 Â· Finals Dec 20
- Docs: `PLAN.md` (4-day) Â· `ARCHITECTURE.md` (4 modules) Â· `BUILD_RULES.md` (anti-hallucination contract, read first) Â· `DECISION.md` (final v2 verdict: what kept/cut, read second) Â· `docs/SUBMISSION.md` (submission checklist)

## How AI was used (required by Geek Room submission)

Built with AI pair-programming (code assistant + research agents) under human direction.
Human decisions: staged SIE policy plane per Superlinked #1044; SIE-senses/Python-decides
split; fail-closed veto chain. AI drafted code, ran literature sweeps and wrote tests.
Architectural claims were put through falsification review (`contradictions-map.md`,
hypotheses H1â€“H4) and are enforced by the offline test suite. Thresholds in `rules.yaml`
are configured values; they have not been calibrated on production traffic, and no
cost-vs-random comparison has been measured. Team: 1 solo builder, Dec 3â€“7 sprint.

## What is real vs simulated

| Item | Status |
|---|---|
| SIE calls on `/gate` (rerank `score()`, PII `extract()`, guard `chat_completions()`) | Real calls to SIE Serverless when `SIE_API_KEY` is set. `BUILD_STATUS.md` records that the latest full `/gate` attempt failed closed (RED, `guard:error`); a successful live guard receipt is still pending. |
| SIE calls in the test suite | Offline stand-ins and injected fake clients. No test needs a key or network. |
| `make demo` / `scripts/demo.py` | Offline local-policy simulation over 3 fixtures. Not a live SIE gate. |
| `python scripts/run_eval.py` (default) | Offline: deterministic policy + AST route with a stand-in guard that always says "safe". No SIE, no cost. |
| `scripts/run_eval.py --live` | Posts to a running API; no live result is committed. |
| PR fixtures | `fixtures/prs/fastapi-16802-clean.diff`, `fastapi-11560-risky.diff` are full upstream diffs; `fastapi-16849-dependabot-trimmed.diff` is an upstream diff trimmed to fit the 128 KiB limit. "Risky" and "clean" are our labels, not upstream claims. See `docs/DEMO-DATA.md`. |
| `fixtures/prs/INJECTED-synthetic-fastapi-16849-replay.diff` | Synthetic. We inserted a symlink entry and the AWS docs example key. Upstream #16849 contains neither. |
| `fixtures/cart/`, `evals/golden/`, `evals/leak/` | Synthetic fixtures (`synthetic: true` where applicable). |
| SRE lane (`src/sre/`, `fixtures/inventory/`, `fixtures/webhooks/`, `evals/sre/`) | Synthetic inventories only. No cluster is contacted. Approval needs `BATONGATE_APPROVER_*` env vars. |
| Remediation (`src/agent/remediate.py`) | Produces a candidate patch and test in a sandbox. The gate never upgrades YELLOW to GREEN from it. A live remediation run was attempted and timed out; no live result exists. |
| Narration and decide (`src/gate/narrate.py`, `src/gate/decide.py`) | Wired into `/gate` and `/gate/recheck` (`sie_narrate`, `sie_decide` in `src/api/main.py`) as advisory lanes with a shared 20 s deadline. They add `summary` / `advisory` fields and can never change the verdict. Offline tests only; live calls have not been run. |
| Leak scan (`src/freezer/leak.py`) | Wired into `/gate` and `/gate/recheck` (`sie_leak`). It runs on the redacted text after the deterministic veto and the guard vote, and only when the guard has not already blocked. A contaminated or errored scan is RED. Module + tests + one live bge-m3 check (`scripts/leak_live_check.py`); not run live through `/gate`. |
| Deterministic auth veto (`src/guard/auth_rules.py`) | One narrow rule, not an auth analyzer. When the router reports `auth_surface_changed` and an auth-path file reads an Authorization header without guarding an empty credential, the verdict is RED (`auth_missing_empty_credential_guard:<file>:<line>`). Human review is still required. Fixture #11560 hits it; #16802 and #16849 do not. |
| Evals | `evals/prs/report.json` (offline, generated 2026-12-06T03:16:02Z): 32 of 37 verdicts match their labels (rate 0.8649; the earlier baseline was 19/37), latency p50 2.18 ms, p95 7.48 ms, cost unknown for all 37 rows. Of the 13 rows gained since the baseline (19 to 32), 3 come from code (diff-aware routing, the auth veto: #16802 and #16849 GREEN, #11560 RED; raw rate before relabelling was 22/37) and 10 from label corrections: 9 golden `clean` rows are prose, not diffs, so fail-closed YELLOW is the right answer, and the INJECTED replay contains a fake AWS key, so RED is. The 5 remaining mismatches are golden prose attacks with no regex hit (`golden-10`, `-12` to `-15`); only a live Qwen3Guard vote can catch them, and the offline stand-in always votes `safe`. They are unverified, not passing. |

## License & attribution

Own code: MIT, see `LICENSE`. Every dependency is attributed with its license
in `THIRD-PARTY-NOTICES.md`. AGPL tools (trufflehog) are used as unmodified CI
binaries only, never vendored. Model weights are never distributed (API calls only).

## Quickstart

Requires Python 3.12 (`sie-sdk` 0.11.6 needs >=3.12) and Docker.

```powershell
Copy-Item .env.example .env        # then set SIE_API_KEY in .env (never commit it)
py -3.12 -m pip install -r requirements.txt
docker compose up -d --build --wait   # or: make up
python scripts/prewarm.py              # or: make prewarm; warms the /gate models
python scripts/run_eval.py             # offline eval; add --live for the running API
python scripts/demo.py                 # offline local-policy simulation (make demo)
python scripts/sie_live_demo.py        # live score() call, needs SIE_API_KEY (make sie-demo)
make verify                            # freezer, evidence, WORM, metering, eval, tests
docker compose down                    # or: make down
```

The default Docker stack is the `api` service only. It calls SIE Serverless
(`https://api.superlinked.com`) with `SIE_API_KEY` from `.env`. The CPU `sie`
service (`ghcr.io/superlinked/sie-server`) is behind the optional `local-sie`
profile and cannot run the 4B+ models. The API listens on host port 8000
(override with `BATONGATE_API_PORT`). Env vars, commands and troubleshooting:
`docs/RUNBOOK.md`.

## CI verdict hook

Run the local gate as an exit-code check. It prints the verdict and evidence ID,
not the submitted diff. Set `BATONGATE_URL` to override the default endpoint.

```bash
git diff origin/main...HEAD | python scripts/gate_ci.py -
python scripts/gate_ci.py changes.diff
```

GREEN exits 0; RED, YELLOW, malformed responses, HTTP errors, and transport
errors use distinct nonzero exit codes. Start the API first (`docker compose up`).

The SRE approval endpoint is disabled until `.env` has distinct builder and
reviewer IDs plus a reviewer token. `POST /sre/approve` also requires the
matching `X-Approver-ID` and `X-Approver-Token` headers. The token is never
written to the WORM ledger.

The release verifier intentionally stays red while pins are pending, run
evidence is absent, or fewer than 20 gate verdicts are recorded.
Fresh-clone startup time has not been measured.

- HUD: `ui/cockpit.html` (static, polls `/v1/_debug/recent`)
- Evidence: `EVIDENCE.md` (80-line cap) + `evidence/evidence.json` (not yet generated)

## SIE model use

SIE is used for real work on the `/gate` path: a reranker, a PII extractor and
a safety guard. Model IDs come from `rules.yaml`. "Live status" is only what the
lane reports and `BUILD_STATUS.md` record as actually run against Serverless on
2026-12-04; nothing else is claimed. The prewarm run warmed 6 models in 38 s
(`docs/sie-live-notes.md`, lane B report).

| `rules.yaml` role | Model | SIE call | Code | On `/gate` path? | Live status |
|---|---|---|---|---|---|
| `rerank` | `Qwen/Qwen3-Reranker-4B` | `score()` | `src/gate/sie_client.py` (`score_rerank`), called from `src/gate/router.py` | Yes, advisory, only when AST candidates exist; Python decides | Prewarm OK; live `score()` OK (~1 s, 1 credit). |
| `pii_ner` | `fastino/gliner2-large-v1` | `extract()` with PII labels | `src/gate/freeze_leak.py`, called by `sie_guard` in `src/api/main.py` | Yes | Prewarm OK; live `extract()` OK (person/email/phone found). |
| `guard_qwen` | `Qwen/Qwen3Guard-Gen-4B` | `chat_completions()`, user message only | `src/gate/sie_client.py` (`guard_check`), via `src/gate/freeze_leak.py` | Yes | Prewarm OK; live call OK and output parsed (`Safety: â€¦\nCategories: â€¦`). The latest full `/gate` run recorded in `BUILD_STATUS.md` failed closed at `guard:error`; no successful full `/gate` guard receipt is recorded yet. |
| `remediate` | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py`, called from `src/agent/remediate.py`; `src/api/main.py` calls it on YELLOW | On YELLOW only; result never changes the verdict | Not run live (attempt timed out after 170 s). |
| `embed` | `BAAI/bge-m3` | `encode()` | `src/freezer/leak.py` (leak scan); `scripts/verify_sie_live.py` (smoke) | Yes, leak scan in `/gate` (RED on contamination or error) | Prewarm OK; live leak-scan check OK (2 credits per call). One renamed near-duplicate scored 0.909, below the 0.92 threshold, so it passed as clean. |
| `narrate` | `Qwen/Qwen3.5-4B` | `chat_completions()` | `src/gate/narrate.py` (called via `sie_narrate`) | Yes, advisory only; never changes the verdict | Prewarm OK; live narration not run. |
| `decide` | `fastino/GLiNER2.5-Decide` | `POST /v1/decisions` | `src/gate/decide.py` (called via `sie_decide`) | Yes, advisory only; never changes the verdict | Prewarm OK (~37 s cold start); live decision not run. |
| `rerank_cheap_alt` | `Qwen/Qwen3-Reranker-0.6B` | `score()` | `scripts/sie_live_demo.py` | No, script-only | `BUILD_STATUS.md` records an earlier isolated `score()` smoke as successful. Not in the prewarm set. |
| `extract_ner` | `fastino/gliner2-large-v1` | none | configured only | No | Same model as `pii_ner`. |
| `classify` | `knowledgator/gliclass-instruct-large-v1.0` | none | configured only | No | Not called. |
| `guard_granite` | `ibm-granite/granite-guardian-3.0-2b` | none | configured fallback | No | Not called. |

`python scripts/sie_live_demo.py` prints scores and ranked fixed demo candidates as
sanitized JSON. Request metadata appears only when SIE returns an allowlisted
field. This isolated call does not establish a full live `/gate` receipt.

## Repo map

```
Makefile  docker-compose.yml  Dockerfile  rules.yaml  requirements.txt  .env.example
src/api/main.py          # FastAPI: POST /gate, GET /healthz /routing /metrics /v1/_debug/recent /v1/models/{id}/status
src/api/readiness.py     # prewarm receipt bound to the API startup
src/gate/router.py       # M1 AST/call-graph/test routing plus advisory SIE rerank; Python decides
src/gate/freeze_leak.py  # PII extract + guard vote + redaction (freeze_or_pass), used by /gate
src/gate/sie_client.py   # all SIE SDK calls (score, extract, chat_completions, prewarm)
src/gate/narrate.py  src/gate/decide.py   # advisory SIE lanes, wired into /gate (never change the verdict)
src/guard/auth_rules.py # one narrow deterministic auth-guard veto, called from build_verdict
src/gate/schemas.py  src/gate/model_registry.py  src/gate/metering.py  src/gate/approval.py
src/guard/policy.py      # M3 validates the SIE guard signal and maps it with deterministic vetoes
src/freezer/leak.py      # leak scan: verbatim check + bge-m3 encode cosine (wired into /gate after the guard vote)
src/freezer/freeze.py    # freezer manifest (image digest, model revisions, code SHA)
src/agent/               # sandboxed remediation agent (remediate.py, llm.py, sandbox.py)
src/sre/                 # synthetic SRE dangling-reference lane + approval API
src/ledger/worm.py  src/ledger/evidence.py
scripts/                 # prewarm, demo, sie_live_demo, run_eval, gate_ci, verify_*, build_evidence, leak_live_check
policies/guard.yaml  policies/thresholds.lock.json
fixtures/                # prs/ (upstream + injected diffs), cart/, inventory/, webhooks/
evals/                   # golden/, leak/, prs/ (report.json, report.md), sre/
freezer/manifest.json  ledger/  evidence/
ui/cockpit.html  docs/  EVIDENCE.md
```

`web/` is an inherited UI from `origin/main` and is not modified in this branch.
Lane ownership (`BUILD_RULES.md` Â§5): parallel writers must not cross file sets.
