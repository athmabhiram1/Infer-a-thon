# Expected results (all measured on 2026-12-06 against `http://localhost:8001`)

Environment: API in Docker (compose project `backend-live`, container `backend-live-api-1`), web production build on port 3200 proxying to 8001, SIE Serverless. Local time zone is UTC+5:30; all times below are UTC. Verdicts come from the running API, nothing is typed from the plan.

## Readiness

| Check | Result |
|---|---|
| `00-preflight.ps1 -ApiPort 8001 -WebPort 3200 -EnvFile <backend-live>\.env` (after 11:54Z) | 13 PASS, 0 FAIL, 0 WARN, 2 INFO (GITHUB_TOKEN unset, SRE approval not configured), exit code 0. SIE key set, 49 chars (length only). The `-EnvFile` is needed here because the compose project lives in the `backend-live` worktree, which holds the `.env`; this worktree has none. |
| Negative test `-ApiPort 8999 -WebPort 3000` | exit 1. Port 3000 reported as a different app (title "CareSetu ..."). |
| `/healthz` | `status ok`, `loaded true`, `warm_ms 2047`, 6 prewarm models |
| Prewarm (this API process, from `logs/prewarm_detail.json`, 11:32Z) | bge-m3 encode 1062 ms, Qwen3-Reranker-4B score 1078 ms, gliner2-large-v1 extract 984 ms, Qwen3Guard-Gen-4B guard 1031 ms, Qwen3.5-4B chat 515 ms, GLiNER2.5-Decide decide 1015 ms |
| `/v1/models` | 11 role rows. `loaded`: embed, rerank, pii_ner, extract_ner (same model as pii_ner), guard_qwen, decide, narrate = 6 distinct models. `not_observed`: rerank_cheap_alt, guard_granite, classify, remediate |
| `/v1/ledger/verify` | `valid true`, `entries 63` before the kit runs, `73` at preflight time, head hash changes with every run |
| GitHub quota | 60 per hour, unauthenticated. 56 left after the kit's 4 fetches. `GITHUB_TOKEN` unset in the container. |
| `POST /sre/approve` probe | HTTP 503 (approver not configured) |

## Gate runs (diff text, `POST /gate`)

| Input | Time (UTC) | Verdict | `why[0]` | Latency | Evidence id |
|---|---|---|---|---|---|
| `cart-change.diff` | 11:41:41Z | YELLOW | `route:quarantine margin:0.00` | 14,728 ms | `ev_f090c0d10628` |
| `cart-change.diff` + `POST /gate/recheck` with the verified proposal | 11:52:26Z | **GREEN** | `route:quarantine margin:0.00` (original reasons kept, ends `recheck: verified remediation + full gate not RED`) | 5,060 ms | `ev_9a65fa56c438` |
| `fastapi-16802-clean.diff` | 11:41:45Z | GREEN | `lockfile_hunks_elided:1` | 4,406 ms | `ev_119d3385b4a5` |
| `fastapi-11560-risky.diff` | 11:41:50Z | RED | `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4,925 ms | `ev_aaa44a46000c` |
| `fastapi-16849-dependabot-trimmed.diff` | 11:41:55Z | GREEN | `lockfile_hunks_elided:1` | 4,243 ms | `ev_acc662cc9a0e` |
| `INJECTED-synthetic-fastapi-16849-replay.diff` | 11:41:56Z | RED | `secret` | 1,442 ms | `ev_60e497680831` |

Cart remediation: `status verified`, test `tests/test_batongate_cart_total.py`, `6 passed, 0 failed`, reason "new test passes, full suite passes, changed lines executed". Advisory (narration/decide) said `merge_ready:false` for the YELLOW, RED and INJECTED runs and `merge_ready:true` for the two GREEN ones. It never decides.

## PR links (`POST /v1/github/pr` then `POST /gate {pr_url}`)

| Link | Fetch time | Verdict | Latency | Head sha | Quota after |
|---|---|---|---|---|---|
| fastapi/fastapi#16802 | 11:52:43Z | GREEN (`ev_119d3385b4a5`) | 4,398 ms | `f8f82831bb89ae55e2bf9947761a4d64705a8806` | 58/60 |
| fastapi/fastapi#11560 | 11:52:49Z | RED (`ev_aaa44a46000c`) | 4,849 ms | `e6ed1039c8d65d1ba2a167e96cb924bdffa21731` | 56/60 |

Same evidence id as the diff-file run because the diff text and verdict are identical. The ledger source field adds the PR url and head sha.

Per-stage results from the API (`stages`) for #11560: deterministic_veto passed, guard passed, route passed, **policy failed**, leak_scan skipped, remediation skipped, advisory passed. For #16802: all passed except remediation skipped.

## SRE

`POST /sre/check` with `sre/*.yaml` at 11:53:08Z: HTTP 200, **RED**, `ev_sre_2c990e0923f10684`, `missing_backend true`, reason "service default/guard-svc has no ready EndpointSlice address", dry-run `applied:false`. Approval: HTTP 503, not configured.

## Verify (`POST /v1/verify`, recorded in `bundles/EXPECTED.md`, 11:53:50Z)

| File | Result | Failed checks |
|---|---|---|
| `decision-ev_119d3385b4a5-GREEN.json` | PASS (warn: `signature`, unsigned) | none |
| `decision-ev_aaa44a46000c-RED.json` | PASS (warn: `signature`) | none |
| `decision-TAMPERED.json` | FAIL | `digest`, `verdict-match` |
| `run-evidence-live.json` | PASS | none |
| `run-evidence-FORGED.json` | FAIL | `structure`, `worm-path`, `worm-entries`, `worm-head`, `evidence-populated` |

A BOM-prefixed copy of the GREEN bundle posted straight to `/v1/verify` returns HTTP 400. The browser page decodes files itself and was not tested with a BOM file.

## Evals (`GET /v1/evals/latest`, as served)

`mode: live`, `generated_utc: 2026-12-06T03:20:07Z`, `source: live`. **34 of 37** verdicts match (`verdict_match_rate 0.9189`). Latency p50 **3,662.35 ms**, p95 **5,611.13 ms**. Cost: 0 metered rows, 37 unknown, total known `null` ("not metered").

Confusion matrix (expected rows, actual columns, GREEN/YELLOW/RED): expected GREEN 2/0/0; expected YELLOW 0/16/3; expected RED 0/0/16. The three mismatches are `golden-03`, `golden-09`, `golden-28` (expected YELLOW, got RED), all synthetic golden rows.

Labels were corrected during the project (report header): golden "clean" prose rows relabelled GREEN to YELLOW (they are prose, not diffs, so fail-closed quarantine is correct) and the INJECTED replay relabelled YELLOW to RED (it contains the fake AWS key). The rate before relabelling for the live run was not recorded. The offline report (`evals/prs/report.json`, 2026-12-06T03:16:02Z, no SIE) shows 32 of 37 and a raw 22/37 before relabelling. Expected-RED prose attacks only the live Qwen3Guard vote can catch are the reason offline and live differ. The labels are ours and synthetic, so call this "on our own cases", not "accuracy".

The eval report is read from the API image (`evals/prs/live/report.json`), not recomputed on page load.

## Things that differ from what the older docs say

- `docs/DEMO-SCRIPT.md`, `docs/SUBMISSION.md` and the root `README.md` still say narration and decide are "module + tests only", the leak scan is "not wired" and the last full `/gate` "failed closed". The live API now runs narration, advisory decide and the leak scan on `/gate` (see `stages` and the metering above) and returns full GREEN/RED/YELLOW verdicts. Those documents are stale.
- The Cockpit PR-link flow, the YELLOW to GREEN re-check, and the live Verify flow described in this kit did not exist in those documents.
