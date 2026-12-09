Workflow: a reviewer opens a pull request on a large real-world repository (the demo diffs come from fastapi/fastapi, stored under `fixtures/prs/` with URL, fetch date and sha256 in `fixtures/prs/manifest.json`); today they eyeball the diff, guess the blast radius, and hope CI catches what they missed. BatonGate does that triage deterministically instead.
Input: a unified PR diff, or a GitHub PR link, via `POST /gate`.
Action: returns GREEN / YELLOW / RED with reasons, route hints, and observed provider metering when available. Missing measurements remain unknown. Remediation and SRE routes are bounded, dry-run-first flows.
Proof: every verdict is appended to a hash-chained ledger. The Verify page and `POST /v1/verify` check a downloaded decision bundle against that ledger on the server. `make verify` and the test suite check the repository. Demo claims must be backed by the live API response or a labeled synthetic replay.

# BatonGate: SIE-native deterministic PR policy gate + explainer (Track 2)

*Every merge is a handoff. BatonGate checks the baton before it passes.*

![Track 2: Agentic Engineering](https://img.shields.io/badge/track-2%20Agentic%20Engineering-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![SIE: Serverless](https://img.shields.io/badge/SIE-Serverless-orange) ![Docker: ready](https://img.shields.io/badge/docker-ready-blue)

Superlinked has permission to republish this project as an example.

`diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
SIE supplies model signals; deterministic Python decides. An LLM may narrate but never decides. Fail-closed.

- Track: Infer-a-Thon Track 2 (Agentic Engineering: reviewing pull requests)
- Build: Dec 3–7 sprint · Submit by Dec 7 · Mentor Dec 12 · Top-5 Dec 14–15 · Finals Dec 20
- Docs: `PLAN.md` (4-day) · `ARCHITECTURE.md` (4 modules) · `BUILD_RULES.md` (anti-hallucination contract, read first) · `DECISION.md` (final v2 verdict: what kept/cut, read second) · `docs/SUBMISSION.md` (submission checklist) · `demo/README.md` (recording kit) · `docs/RUNBOOK.md` (Docker, ports, troubleshooting)

---

## Contents

- [SIE model use](#sie-model-use)
- [Demo video](#demo-video)
- [Quickstart](#quickstart)
- [Deck assets](#deck-assets)
- [Verification](#verification)
- [Eval](#eval)
- [What is real vs simulated](#what-is-real-vs-simulated)
- [CI verdict hook](#ci-verdict-hook)
- [How AI was used](#how-ai-was-used-required-by-geek-room-submission)
- [License & attribution](#license--attribution)
- [Repo map](#repo-map)

---

---

## Demo video

[![BatonGate demo — SIE gives signals, Python decides](ppt/01-landing-hero-1440.png)](https://youtu.be/oZ98-LPMgBc)

**[▶ Watch the demo (3 min)](https://youtu.be/oZ98-LPMgBc)** — real FastAPI PRs gated live (GREEN + RED), YELLOW quarantined and fixed by the sandboxed agent, SRE dry-run approval, and bundle verification where tampered evidence fails.

---

## SIE model use

All SIE calls go to SIE Serverless (`https://api.superlinked.com`) with `SIE_API_KEY`. Model IDs come from `rules.yaml`. "Live-verified" means the call appears in a measured live run recorded in `demo/EXPECTED-RESULTS.md` (2026-12-06, API in Docker, SIE Serverless) or, where marked, in an earlier lane report (`BUILD_STATUS.md`, `docs/sie-live-notes.md`).

On 2026-12-06 prewarm took these times per model (`logs/prewarm_detail.json`, 11:32Z): bge-m3 encode 1062 ms, Qwen3-Reranker-4B score 1078 ms, gliner2-large-v1 extract 984 ms, Qwen3Guard-Gen-4B guard 1031 ms, Qwen3.5-4B chat 515 ms, GLiNER2.5-Decide decide 1015 ms. `/healthz` then reported `loaded true`, `warm_ms 2047`, 6 prewarm models.

| `rules.yaml` role | Model | SIE call | Code | On `/gate` path? | Live-verified |
|---|---|---|---|---|---|
| `pii_ner` | `fastino/gliner2-large-v1` | `extract()` with PII labels | `src/gate/freeze_leak.py`, called by `sie_guard` in `src/api/main.py` | Yes | 2026-12-06 (prewarm and every gated diff) |
| `guard_qwen` | `Qwen/Qwen3Guard-Gen-4B` | `chat_completions()`, user message only | `src/gate/sie_client.py` (`guard_check`), via `src/gate/freeze_leak.py` | Yes | 2026-12-06 (the `guard` stage passed on the GREEN, YELLOW and RED diffs in `demo/EXPECTED-RESULTS.md`) |
| `embed` | `BAAI/bge-m3` | `encode()` | `src/freezer/leak.py` (leak scan, `sie_leak` in `src/api/main.py`, helpers in `src/gate/pipeline_extras.py`) | Yes, leak scan after the veto and guard vote; contamination or error is RED | 2026-12-06 (the `leak_scan` stage passed on PR #16802 and #11560 runs). Earlier isolated check 2026-12-04: a renamed near-duplicate scored 0.909, below the 0.92 threshold, so it passed as clean |
| `rerank` | `Qwen/Qwen3-Reranker-4B` | `score()` | `src/gate/sie_client.py` (`score_rerank`), called from `src/gate/router.py` | Yes, advisory, only when AST candidates exist; Python decides | 2026-12-06 (prewarm and the `route` stage) |
| `narrate` | `Qwen/Qwen3.5-4B` | `chat_completions()` | `src/gate/narrate.py` (`sie_narrate`) | Advisory only: fills `summary`, never changes the verdict. 20 s deadline | 2026-12-06 (`summary` returned on live runs) |
| `decide` | `fastino/GLiNER2.5-Decide` | `POST /v1/decisions` | `src/gate/decide.py` (`sie_decide`) | Advisory only: fills `advisory` (`merge_ready`, `decision`, `confidence`), never changes the verdict. 20 s deadline | 2026-12-06 (`advisory` returned on live runs) |
| `remediate` | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py`, called from `src/agent/remediate.py`; `src/api/main.py` runs it in a temp sandbox on YELLOW, 90 s bound | On YELLOW only; the result is a proposal and never changes the verdict by itself | 2026-12-06: the cart YELLOW (`ev_f090c0d10628`) returned `status verified`, test `tests/test_batongate_cart_total.py`, 6 passed, 0 failed. The response does not echo the model ID; the code path uses `models.remediate` from `rules.yaml`. `/v1/models` still lists it as `not_observed` because it is not in the prewarm set |
| `agent_loop` (triage planner) | `Qwen/Qwen3.5-4B` | `chat_completions()` with `tools=` (tool calling) | `src/agent/triage.py`, tools in `src/agent/tools.py`, run after the verdict is computed | Sidecar only: annotates the verdict, never decides. The model picks which checks to run (max 2 tool calls); Python picks the verdict. On unless `BATONGATE_AGENT_LOOP` is off; any failure returns `agent_loop: skipped` | Not yet live-verified (no live trace recorded). The reducer is independent in offline tests, which use a fake planner; record a live run (`scripts/agent_live_proof.py`) before claiming it |
| `rerank_cheap_alt` | `Qwen/Qwen3-Reranker-0.6B` | `score()` | `scripts/sie_live_demo.py` | No, script-only | 2026-12-04 isolated `score()` smoke, per `BUILD_STATUS.md`. Not in the prewarm set |
| `extract_ner` | `fastino/gliner2-large-v1` | none | configured only | No | Same model as `pii_ner` |
| `classify` | `knowledgator/gliclass-instruct-large-v1.0` | none | configured only | No | Not called (`not_observed`) |
| `guard_granite` | `ibm-granite/granite-guardian-3.0-2b` | none | configured fallback | No | Not called (`not_observed`) |

Six distinct models read `loaded` on `GET /v1/models` on 2026-12-06 (embed, rerank, pii_ner, guard_qwen, decide, narrate); `extract_ner` shares the `pii_ner` model, and the other four roles read `not_observed`.

Two caveats on metering. First, `served_by` reads `local` on every Serverless call (the value is copied from SIE response metadata), so it is not proof of where the model ran; the credits (`credits_charged`) and token counts in the response `metering` are the better evidence. Second, cost is reported as "not metered": SIE reports credits, and no dollar value is invented.

`python scripts/sie_live_demo.py` prints scores for fixed demo candidates as sanitized JSON. It is an isolated `score()` call, not a `/gate` run.

---

## Agentic triage sidecar (annotate-only)

After the Python verdict is final, an optional sidecar lets a small model choose which read-only checks to look at. It does not take part in the decision.

- Planner: `Qwen/Qwen3.5-4B` through SIE `chat_completions()` with tool calling (`tools=`).
- Tools: 7, all read-only (changed files, path classification, blast radius, PII check, guard vote, duplicate lookup, test mapping).
- Budget: at most 2 tool calls per run, then the planner submits a proposal.
- Annotate-only: the Python verdict is final. The agent never upgrades a RED and never downgrades a GREEN. Python recomputes its own answer from the same evidence and that answer wins.
- Failure handling: bad JSON, a timeout, an SIE error or a disabled flag all produce `agent_loop: skipped` and leave the verdict unchanged.
- Switch: env `BATONGATE_AGENT_LOOP` (default on; `0`/`off`/`false`/`no` disables; listed in `.env.example`).
- Tool choice: the planner sees a summary of the change and picks the checks itself, so the tool order can differ per diff. Whether it does on live runs is what the `KILL TEST` line of `scripts/agent_live_proof.py` reports. No live result is recorded yet.
- Output: the verdict carries an `agent_loop` field with `agent_proposed`, `python_computed`, `gate_verdict`, `recompute_matches_gate`, `agreement`, `reducer`, `evidence_basis` and a short tool trace.
- Independent reducer: `python_computed` is recomputed by `recompute_verdict` (`src/agent/triage.py`) from the tool evidence plus the gate's existing deterministic functions (veto, guard policy, auth rule, path classes, blast radius, test map, leak). It never reads the gate verdict. `agreement` means the model's proposal equals this recompute. `recompute_matches_gate` compares the recompute with the real verdict, and can be false because the recompute simplifies the YELLOW rules. `reducer` is `independent`, or `echo_fallback` (recompute could not run, so `python_computed` copies the gate verdict and the agreement is trivial).
- Injection suppression: instruction-like text and secrets in the diff are detected with regexes and replaced with `[SUPPRESSED_INSTRUCTION_LIKE_TEXT]` or `[REDACTED_SECRET]` before the planner sees them. The result carries `suppressed` and `suppressed_reasons`. A secret in a diff is still a RED through the deterministic veto.

The model picked the path. Python picked the verdict.

Gate upgrades on this branch (all advisory or idempotent, none changes a verdict):
- Decisions upgrade: `src/gate/decide.py` sends one `/v1/decisions` request with a predicate (`blocks_merge`), a choice (`merge_readiness`) and a score (`risk`). `merge_ready` is true only when the probabilities pass the thresholds `decide_blocks_merge_max_p` and `decide_risk_max_level` in `rules.yaml`. Advisory only. Whether `merge_ready` differs between PR 16802 and PR 11560 on live SIE is not measured yet.
- Re-gate cache: for a `pr_url` request, the same owner/repo/PR/head sha, diff hash, budget and policy revision returns the earlier result. A hit re-verifies the evidence id and the ledger chain, makes zero SIE calls and writes no new ledger row. The response has a `cache` field. The cache is in memory and a restart clears it. Zero SIE calls is proven offline only.
- Severity-gated comment log: `src/gate/comment_log.py` keeps findings only with `file:line`, verbatim redacted evidence and a policy reference, at most 3 per comment.
- Eval harness: `scripts/eval_harness.py` runs the demo diffs through `/gate` in-process and writes `runs/<UTC ts>/` (`report.md`, `report.json`, per-case response, transcript and meta). See [docs/EVAL-HARNESS.md](docs/EVAL-HARNESS.md).
  ```powershell
  python scripts\eval_harness.py                          # offline, no credits
  python scripts\eval_harness.py --live --repeat 2        # real SIE, uses credits
  python scripts\eval_harness.py --live --agent-loop on   # records live agent traces
  python scripts\agent_live_proof.py                      # live proof plus KILL TEST line
  ```
Related, both optional:
- Dry-run comment log: `src/gate/comment_log.py` records the PR comment BatonGate would post (`would_post`) and serves it at `GET /v1/comments/{evidence_id}`. Nothing is posted to GitHub. Switch: `BATONGATE_COMMENT_LOG` (default on).
- MCP server: `src/mcp/server.py` exposes read-only triage tools over stdio, started with the compose profile `mcp`. Setup and client configuration: [docs/MCP.md](docs/MCP.md).

Limits: a 4B planner has weak path diversity and often picks the same tools, and agreement can be trivial (always, when `reducer` is `echo_fallback`). It can also be skipped on a timeout. See "Where the agent loop fails" in `demo/EXPECTED-RESULTS.md`. The sidecar is a trace and a cross-check, not a second decision-maker.

## Quickstart

Requires Docker and an SIE key. The containerized stack needs no host Python or Node — those are only for the manual host paths further below.

```powershell
Copy-Item .env.example .env   # then set SIE_API_KEY in .env (never commit it)
docker compose up -d --build  # API :8000 + web :3000 + one-shot SIE prewarm
```

### Startup menu

| Want | Run / open |
|---|---|
| Web UI | http://localhost:3000 → Cockpit at http://localhost:3000/cockpit |
| API health | http://localhost:8000/healthz (`loaded:true` means the SIE models are warm) |
| Pre-recording check | `powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1` (read-only PASS/WARN/FAIL) |
| Stop everything | `docker compose down` |
| Ports taken? | `$env:BATONGATE_API_PORT='8001'; $env:BATONGATE_WEB_PORT='3001'; docker compose up -d --build` |
| API restarted since? | `docker compose up prewarm` (the warm receipt is bound to the API startup, see below) |

Prewarm is not optional, but `docker compose up` already runs it: the one-shot `prewarm` service warms the 6 SIE models against the healthy API, then exits. The API only accepts gate calls when the prewarm receipt in `logs/prewarm.json` matches the running process. After any API restart or recreate outside of `up` (e.g. `docker compose restart api`), `/healthz` shows `loaded:false` and `POST /gate` returns a RED "prewarm readiness receipt missing" until you run `docker compose up prewarm` again — or host-side `python scripts/prewarm.py` (needs `py -3.12 -m pip install -r requirements.txt` first for `sie-sdk`, and `$env:BATONGATE_HEALTHZ_URL` pointed at your API port, e.g. `http://localhost:8001/healthz`).

Ports and optional variables:

| Item | Default | Notes |
|---|---|---|
| API | host port 8000 | Set `BATONGATE_API_PORT` before `docker compose up` to move it. Another project may hold 8000. |
| Web app | host port 3000 (compose `web` service) | Set `BATONGATE_WEB_PORT` before `docker compose up` to move it. The compose web image bakes the proxy target `http://api:8000`, so it follows the API inside the container network regardless of host ports. |
| `BATONGATE_API_URL` | `http://localhost:8000` (default in `web/next.config.ts`, the default Docker port) | Server-side only. The web app proxies `/api/gate/*` to it. Rewrites are baked in at build time, so set it before `npm run build` if your API is on another port. |
| `GITHUB_TOKEN` | unset | Optional. Used only to call `api.github.com` when gating a PR by link. Without it GitHub allows 60 requests per hour per IP (2 per new PR); with a fine-grained read-only token (Pull requests and Contents) 5,000 per hour and private repos. Never logged or returned. Recreate the container after setting it. |
| `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` | unset | Only needed for the SRE approval step. Without them `POST /sre/approve` returns HTTP 503. |

Prefer the compose `web` service above (zero host setup). To run the web app on the host instead, you need Node.js and npm. Web app (`web/`, Next.js 16, React 19, Tailwind 4):

```powershell
cd web
npm install
$env:BATONGATE_API_URL = 'http://localhost:8000'   # match your API port
npm run build
npm run start                                      # http://localhost:3000
```

On the host, move the web port with `npm run start -- -p 3200`.

Pages: `/` overview, `/cockpit` (paste a diff or a GitHub PR link, gate it, remediate, re-check), `/decision/[id]`, `/ledger` (verify the hash chain), `/verify` (check a decision bundle or run evidence), `/models` (live `/v1/models` status), `/evals`, `/sre`, `/how-it-works`, `/run-locally`. The browser calls only same-origin `/api/gate/*`. More in `web/README.md`.

Demo kit (`demo/`, Windows PowerShell): `demo/01-start.ps1` starts API and web, `demo/00-preflight.ps1` is a read-only PASS/WARN/FAIL check, `demo/02-make-bundles.ps1` regenerates the Verify-page files from the live API, `demo/03-sie-proof.ps1` shows loaded models and metering, `demo/SCRIPT.md` is the timed script, and `demo/EXPECTED-RESULTS.md` records every measured result. Pass `-ApiPort` and `-WebPort` if you use non-default ports. Details in `demo/README.md`.

---

## Deck assets

Slide-ready screenshots of the landing page and cockpit live in [`ppt/`](ppt/):

| Shot | Deck slide | File |
|---|---|---|
| Landing hero | Slide 1 (title) | [`01-landing-hero-1440.png`](ppt/01-landing-hero-1440.png) |
| Command deck | Slide 3 | [`03-zone-command-deck.png`](ppt/03-zone-command-deck.png) |
| Cockpit brief | Slide 4 | [`04-zone-brief.png`](ppt/04-zone-brief.png) |
| YELLOW verdict (`ev_1805d35e7910`) | Slide 5 | [`05-zone-gate-verdict.png`](ppt/05-zone-gate-verdict.png) |
| Evidence & audit | Slides 6/7 | [`06-zone-evidence-audit.png`](ppt/06-zone-evidence-audit.png) |
| Decision loop | Slide 7 | [`07-zone-decision-loop.png`](ppt/07-zone-decision-loop.png) |
| Cost strip (COST_USD "not metered") | Slide 8 | [`08-cost-strip.png`](ppt/08-cost-strip.png) |
| Mobile cockpit | Slide 9 | [`m2-cockpit-top-390.png`](ppt/m2-cockpit-top-390.png) |
| Full-page captures | Appendix only | [`02-cockpit-full-1440.png`](ppt/02-cockpit-full-1440.png), [`m4-cockpit-full-390.png`](ppt/m4-cockpit-full-390.png) |

<img src="ppt/01-landing-hero-1440.png" width="600" alt="BatonGate landing hero">
<img src="ppt/05-zone-gate-verdict.png" width="600" alt="Real YELLOW gate verdict ev_1805d35e7910">

Offline helpers (no key or network): `python scripts/run_eval.py` (offline eval), `python scripts/demo.py` (`make demo`, offline local-policy simulation over 3 fixtures). With the API running: `python scripts/run_eval.py --live`.

`docker compose down` stops the stack. Bare `docker compose up` starts `api`, `web`, and the one-shot `prewarm` (which warms SIE models against the healthy API, then exits). The CPU `sie` service stays behind the optional `local-sie` profile and cannot run the 4B+ models.

---

## Verification

1. Test suite, offline, no key or network: `python -m pytest tests -q`. On 2026-12-06 in the frontend lane worktree: 646 passed, 2 skipped. On branch `feature/agent-triage` (Python 3.12 with `sie_sdk`, and 3.11 without it): 861 passed, 2 skipped.
2. Ledger chain, live: the Ledger page "Verify chain" button, or `GET /v1/ledger/verify` (returned `valid true`; `entries` grows with every run).
3. Decision bundle, live: the Cockpit and `/decision/[id]` export a bundle (`GET /v1/decisions/{evidence_id}/bundle`). The Verify page, or `POST /v1/verify`, compares it with the server ledger. The ledger is the trust root; a file is never trusted for its own claims. Committed examples are in `demo/bundles/` (`EXPECTED.md` has the measured outcome of each: GREEN and RED bundles PASS, `decision-TAMPERED.json` FAILS on `digest` and `verdict-match`, `run-evidence-live.json` PASSES, `run-evidence-FORGED.json` FAILS). They stay valid only while the ledger that issued them persists; `demo/02-make-bundles.ps1` regenerates them.
4. Run evidence, live: `GET /v1/evidence/run` builds evidence from the ledger and the prewarm receipt; the Verify page and `/v1/verify` check it.
5. Signing: cosign signing is not enabled (no cosign binary in the image), so bundles carry an explicit unsigned fallback and `/v1/verify` reports the `signature` check as a warning, not a pass. The ledger is the trust root.
6. Repository verifier: `make verify` runs the freezer, evidence, WORM chain, metering and lane-eval checks plus pytest. It needs `ledger/audit.jsonl` and `evidence/evidence.json`, which are not in a fresh clone (the running API writes the ledger; `make evidence` builds the evidence file), so it stays red until those exist and `make freeze` has been re-run after the last commit.
7. Eval, see the next section for the exact numbers and how to read them.

Measured gate results on 2026-12-06 (from `demo/EXPECTED-RESULTS.md`, API on port 8001 that day because 8000 was taken; the default is 8000):

| Input | Verdict | Latency | Evidence id |
|---|---|---|---|
| `cart-change.diff` (synthetic) | 🟡 YELLOW | 14,728 ms (includes remediation) | `ev_f090c0d10628` |
| same, after `POST /gate/recheck` with the verified proposal | 🟢 GREEN | 5,060 ms | `ev_9a65fa56c438` |
| `fastapi-16802-clean.diff` | 🟢 GREEN | 4,406 ms | `ev_119d3385b4a5` |
| `fastapi-11560-risky.diff` | 🔴 RED, `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4,925 ms | `ev_aaa44a46000c` |
| `fastapi-16849-dependabot-trimmed.diff` | 🟢 GREEN | 4,243 ms | `ev_acc662cc9a0e` |
| `INJECTED-synthetic-fastapi-16849-replay.diff` (synthetic) | 🔴 RED, `secret` | 1,442 ms | `ev_60e497680831` |
| PR link fastapi/fastapi#16802 (head `f8f82831bb89ae55e2bf9947761a4d64705a8806`) | 🟢 GREEN | 4,398 ms | `ev_119d3385b4a5` |
| PR link fastapi/fastapi#11560 (head `e6ed1039c8d65d1ba2a167e96cb924bdffa21731`) | 🔴 RED | 4,849 ms | `ev_aaa44a46000c` |
| `POST /sre/check` on `demo/sre/*.yaml` (synthetic YAML) | 🔴 RED, `ev_sre_2c990e0923f10684`, dry-run `applied:false` | not recorded | |

---

## Eval

Live, `evals/prs/live/report.json` (`mode live`, generated 2026-12-06T03:20:07Z, served at `GET /v1/evals/latest`): 34 of 37 verdicts match their labels (`verdict_match_rate 0.9189`). Latency p50 3,662.35 ms, p95 5,611.13 ms. Cost: 0 metered rows, 37 unknown. Rows by expected label (columns GREEN/YELLOW/RED): expected GREEN 2/0/0, expected YELLOW 0/16/3, expected RED 0/0/16. The three mismatches are `golden-03`, `golden-09`, `golden-28` (expected YELLOW, got RED), all synthetic golden rows.

Offline, `evals/prs/report.json` (generated 2026-12-06T03:16:02Z, no SIE): 32 of 37 (rate 0.8649), latency p50 2.18 ms, p95 7.48 ms, cost unknown for all 37 rows. The raw rate before label corrections was 22/37, and an earlier baseline was 19/37. The offline stand-in guard always votes `safe`, so golden prose attacks that only a live Qwen3Guard vote can catch (`golden-10`, `-12` to `-15`) are mismatches offline and unverified there.

The labels are ours and partly synthetic, and some were corrected during the project: golden "clean" prose rows were relabelled GREEN to YELLOW (prose is not a diff, so fail-closed quarantine is correct) and the INJECTED replay YELLOW to RED (it contains a fake AWS key). The pre-relabelling rate for the live run was not recorded. Read this as "on our own cases", not as accuracy. Thresholds in `rules.yaml` are configured values, not calibrated on production traffic, and no cost-versus-random comparison has been measured.

---

## What is real vs simulated

| Item | Status |
|---|---|
| SIE calls on `/gate` | Real calls to SIE Serverless: `extract()` (gliner2), `chat_completions()` (Qwen3Guard), `encode()` (bge-m3 leak scan), `score()` (Qwen3-Reranker-4B). Advisory: `chat_completions()` (Qwen3.5-4B narrate) and `POST /v1/decisions` (GLiNER2.5-Decide). The 2026-12-06 live runs above returned full GREEN/YELLOW/RED verdicts; the older `guard:error` failure recorded on 2026-12-04 is no longer the current state. A blocked diff skips later stations (shown as skipped in `stages`). |
| SIE calls in the test suite | Offline stand-ins and injected fake clients. No test needs a key or network. |
| `make demo` / `scripts/demo.py` | Offline local-policy simulation over 3 fixtures. Not a live SIE gate. |
| `python scripts/run_eval.py` (default) | Offline: deterministic policy + AST route with a stand-in guard that always says "safe". No SIE, no cost. |
| `scripts/run_eval.py --live` | Posts to a running API. The committed result is `evals/prs/live/report.json` (2026-12-06T03:20:07Z, numbers above). |
| PR fixtures | `fixtures/prs/fastapi-16802-clean.diff`, `fastapi-11560-risky.diff` are full upstream diffs; `fastapi-16849-dependabot-trimmed.diff` is an upstream diff trimmed to fit the 128 KiB limit. "Risky" and "clean" are our labels, not upstream claims. See `docs/DEMO-DATA.md`. |
| `fixtures/prs/INJECTED-synthetic-fastapi-16849-replay.diff` | Synthetic and labelled so. We inserted a symlink entry and the AWS docs example key. Upstream #16849 contains neither. |
| PR by link | Real. `POST /v1/github/pr` and `POST /gate {pr_url}` fetch the diff and metadata from the GitHub API on the server, so the head sha in the ledger source field comes from GitHub, not from the client. Verified on #16802 and #11560 on 2026-12-06 without `GITHUB_TOKEN` (unauthenticated quota 60 per hour). The #16849 link was not exercised. |
| `fixtures/cart/`, `evals/golden/`, `evals/leak/` | Synthetic fixtures (`synthetic: true` where applicable). |
| SRE lane (`src/sre/`, `demo/sre/`, `fixtures/inventory/`, `fixtures/webhooks/`, `evals/sre/`) | Synthetic YAML inventories only. No cluster is contacted; the dry-run returned `applied:false`. The approval flow was not exercised live: `POST /sre/approve` returned HTTP 503 because approvers are not configured. |
| Remediation (`src/agent/remediate.py`) | Real on the cart fixture: a candidate test generated by the remediate model, run in a sandbox, then confirmed by a full re-check (`POST /gate/recheck`, YELLOW to GREEN on 2026-12-06). Only a YELLOW can upgrade this way. A RED cannot. When no target project tree exists for a diff, the proposal is `unavailable` and the verdict is unchanged. |
| Narration and decide | Wired into `/gate` and `/gate/recheck` as advisory lanes. They add `summary` and `advisory` fields and cannot change the verdict. In the 2026-12-06 runs `merge_ready` was false for the YELLOW, RED and INJECTED runs and true for the two GREEN fixture runs. |
| Leak scan (`src/freezer/leak.py`) | Wired into `/gate` and `/gate/recheck`. It runs on the redacted text after the deterministic veto and the guard vote, only when the guard has not already blocked. A contaminated or errored scan is RED. |
| Deterministic auth veto (`src/guard/auth_rules.py`) | One narrow rule, not an auth analyzer. When the router reports `auth_surface_changed` and an auth-path file reads an Authorization header without guarding an empty credential, the verdict is RED. Human review is still required. This is a static finding in the fetched diff, not a claim about FastAPI's live HTTP response. Fixture #11560 hits it; #16802 and #16849 do not. |
| Verify and ledger | Real. Bundles are checked against the server ledger. cosign signing is not enabled, so bundles are unsigned-fallback and the `signature` check is a warning. The Verify page decodes uploaded files in the browser; a BOM-prefixed JSON file posted directly to `/v1/verify` returns HTTP 400. |
| Web app (`web/`) | Real Next.js 16 app that calls the API through `/api/gate/*`. `/_kit` is a hidden component gallery with synthetic data. |
| `GET /v1/models/{id}/status` | Reads the same prewarm receipt as `GET /v1/models`, then per-process probes, and returns `unknown` only when neither lists the model. The container running on 2026-12-06 predates this fix and still returned `unknown`; rebuild the image to pick it up. |
| Evals | See the Eval section. Labels are ours. |

---

## CI verdict hook

Run the local gate as an exit-code check. It prints the verdict and evidence ID,
not the submitted diff. Set `BATONGATE_URL` (full `/gate` URL, e.g. `http://localhost:8000/gate`) to override the default endpoint.

```bash
git diff origin/main...HEAD | python scripts/gate_ci.py -
python scripts/gate_ci.py changes.diff
```

GREEN exits 0; RED, YELLOW, malformed responses, HTTP errors, and transport
errors use distinct nonzero exit codes. Start the API first (`docker compose up`).

The SRE approval endpoint is disabled until `.env` has distinct builder and
reviewer IDs plus a reviewer token. `POST /sre/approve` also requires the
matching `X-Approver-ID` and `X-Approver-Token` headers. The token is never
written to the WORM ledger. Fresh-clone startup time has not been measured.

---

## How AI was used (required by Geek Room submission)

Built with AI pair-programming (code assistant + research agents) under human direction.
Human decisions: staged SIE policy plane per Superlinked #1044; SIE-senses/Python-decides
split; fail-closed veto chain. AI drafted code, ran literature sweeps, wrote tests, and
drafted the web app and these docs; the measured numbers in this README were copied from
live runs recorded in `demo/EXPECTED-RESULTS.md` and `evals/prs/live/report.json`, not
produced by the model. Architectural claims were put through falsification review
(`contradictions-map.md`, hypotheses H1–H4) and are enforced by the offline test suite.
Thresholds in `rules.yaml` are configured values; they have not been calibrated on
production traffic. Team: 1 solo builder, Dec 3–7 sprint.

---

## License & attribution

Own code: MIT, see `LICENSE`. Every dependency is attributed with its license
in `THIRD-PARTY-NOTICES.md`. AGPL tools (trufflehog) are never vendored and are not
in the Docker image. Model weights are never distributed (API calls only).

---

## Repo map

```
Makefile  docker-compose.yml  Dockerfile  rules.yaml  requirements.txt  .env.example
src/api/main.py          # FastAPI: POST /gate, /gate/recheck; GET /healthz /routing /metrics /v1/_debug/recent /v1/models/{id}/status
src/api/read_routes.py   # GET /v1/decisions, /v1/ledger/verify, /v1/evals/latest, /v1/models
src/api/verify_routes.py # GET /v1/decisions/{id}/bundle, /v1/evidence/run; POST /v1/verify
src/api/github_pr.py     # POST /v1/github/pr and PR-by-link fetch (GITHUB_TOKEN optional)
src/api/readiness.py     # prewarm receipt bound to the API startup
src/gate/router.py       # AST/call-graph/test routing plus advisory SIE rerank; Python decides
src/gate/freeze_leak.py  # PII extract + guard vote + redaction (freeze_or_pass), used by /gate
src/gate/sie_client.py   # all SIE SDK calls (score, extract, chat_completions, encode, prewarm)
src/gate/pipeline_extras.py  # leak scan, advisory lanes, remediation proposal store
src/gate/narrate.py  src/gate/decide.py   # advisory SIE lanes (never change the verdict)
src/guard/auth_rules.py  src/guard/policy.py   # narrow auth veto; guard signal + deterministic vetoes
src/freezer/leak.py      # leak scan: verbatim check + bge-m3 encode cosine
src/freezer/freeze.py    # freezer manifest (image digest, model revisions, code SHA)
src/agent/               # sandboxed remediation agent (remediate.py, llm.py, sandbox.py)
src/sre/                 # synthetic SRE dangling-reference lane + approval API
src/ledger/              # worm.py (hash chain), evidence.py (bundles), live_evidence.py
scripts/                 # prewarm, demo, sie_live_demo, run_eval, gate_ci, verify_*, build_evidence, leak_live_check
web/                     # Next.js app (pages listed above)
demo/                    # recording kit: scripts, SCRIPT.md, real diffs, bundles, EXPECTED-RESULTS.md
policies/  fixtures/  evals/  freezer/manifest.json  ui/cockpit.html  docs/  EVIDENCE.md
```

`ui/cockpit.html` is the older static HUD (polls `/v1/_debug/recent`); the Next.js app under `web/` is the main UI.
Lane ownership (`BUILD_RULES.md` §5): parallel writers must not cross file sets.
