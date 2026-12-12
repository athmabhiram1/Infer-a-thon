# Expected results (measured 2026-12-07, 12:54 to 13:15 UTC, against `http://localhost:8000`)

Environment: API in Docker (container `final-api-1`, branch `release/final`), web production build on port 3000 proxying to 8000, SIE Serverless. Local time zone is UTC+5:30. Verdicts come from the running API; nothing is typed from the plan. The ledger is shared with other testers, so entry counts differ every run: read them off the page.

## Readiness

| Check | Result |
|---|---|
| `demo\00-preflight.ps1` (no flags) | All checks passed, 0 warnings, exit 0. Docker, container healthy, SIE key set (length only), `/healthz` `loaded true` (`warm_ms 2796`), 6 prewarm models, web title "BatonGate: ...", web proxy ok, ledger valid, 6 distinct models loaded of 11 roles, GitHub quota 60/60 at the start, `GITHUB_TOKEN` unset (INFO), SRE approval "approver id + token are set in the container" (INFO). |
| `/v1/models` | `loaded`: embed (bge-m3), rerank (Qwen3-Reranker-4B), pii_ner and extract_ner (gliner2-large-v1), guard_qwen (Qwen3Guard-Gen-4B), decide (GLiNER2.5-Decide), narrate (Qwen3.5-4B). `not_observed`: rerank_cheap_alt, guard_granite, classify, remediate. |
| GitHub quota | 60 at the start, 56 after the dry run (two uncached PR fetches, 4 requests; the shared IP counts everything). |
| Bundles | `02-make-bundles.ps1` exit 0: PASS, PASS, FAIL, PASS, FAIL. All files UTF-8 without BOM and with LF endings (checked byte by byte). |

## Beat timing table (UI, Playwright, 1440x900)

Wall clock from the click to the result text being in the DOM. "API" is the `LATENCY_MS` the page shows. All beats passed their DOM assertions.

| Beat | Measured | API / note | Pass |
|---|---|---|---|
| Overview load, heading "A pull-request gate that shows its work." | 0.8 s | | PASS |
| Cockpit load | 0.6 s | | PASS |
| Fetch PR 16802 / 11560 | 2.3 s new, 0.1 to 0.2 s cached | cached for 5 min in the API | PASS |
| Gate 16802: GREEN `ev_119d3385b4a5` | 4.5 s | 4,065 to 4,228 ms | PASS |
| Gate 11560: RED `ev_aaa44a46000c` | 4.4 to 4.5 s | 4,287 to 4,326 ms | PASS |
| Cart paste diff: YELLOW `ev_f090c0d10628` | 12.8 to 14.3 s | 12,421 to 12,519 ms (31.5 s once in an API run) | PASS |
| Expand "Remediation proposal verified" | 0.5 s | status verified, pytest "6 passed, 0 failed" in this run (the count varies between runs) | PASS |
| Re-check with proposal: GREEN `ev_9a65fa56c438` | 5.5 s | 4,194 ms | PASS |
| Recent decisions row, METERING JSON | 0.6 to 1.2 s | 4 calls, credits per call vary by run (5, 1, 2, 15 on 2026-12-06; 0, 2, 2, 15 on 2026-12-12) | PASS |
| SRE: Load sample + Check webhooks: RED | 0.2 s | `ev_sre_2c990e0923f10684` | PASS |
| SRE: Approve (single use) | about 1.5 s | ring 120 s | PASS |
| SRE: Re-gate | 0.2 to 2.5 s | RED again, "Approval consumed" | PASS |
| SRE: paste fixed manifests + Check webhooks: GREEN | 0.1 s | `ev_sre_6633a0d0073b216f`, "Nothing to approve." | PASS |
| Models page | 0.6 s | three groups, four verdict-path models LOADED | PASS |
| Verify: latest bundle + Verify | 0.5 to 2 s | PASS with `warn: Signature envelope` | PASS |
| Verify: Tamper + Verify | 0.4 s | FAIL: digest, verdict-match | PASS |
| Verify: forged run evidence | under 2 s | FAIL: structure, worm-path, worm-head, evidence-populated | PASS |
| Verify: Run evidence + Verify | under 2 s | PASS | PASS |
| Ledger: Verify chain | 0.1 to 0.8 s | CHAIN VALID | PASS |
| Evals page | 0.6 s | "34/37", P50 3,662 ms, P95 5,611 ms (a 2026-12-12 rerun gave P95 6,982 ms; P50 stayed 3,545 to 3,662 ms) | PASS |

## Gate runs through the UI

| Input | Verdict | First WHY line | Stations (1 to 6) | Evidence id |
|---|---|---|---|---|
| fastapi#16802 link | GREEN | `lockfile_hunks_elided:1` (then `low_risk_paths_only`, `touches_lockfile`, `touches_tests`) | all passed | `ev_119d3385b4a5`, source `fastapi/fastapi#16802 @ f8f8283` |
| fastapi#11560 link | RED | `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | veto, PII, guard, route passed; **leak scan skipped**; **policy failed** | `ev_aaa44a46000c`, source `fastapi/fastapi#11560 @ e6ed103` |
| `cart-change.diff` | YELLOW | `route:quarantine margin:0.00` | all passed | `ev_f090c0d10628` |
| cart + Re-check with proposal | GREEN | `route:quarantine margin:0.00`, ends `recheck: verified remediation + full gate not RED` (the stale "remediation pending" line is gone) | n/a | `ev_9a65fa56c438`, banner "Re-check of ev_f090c0d10628, which was YELLOW." |

Advisory chips: 16802 "advisory: merge ready", confidence 0.70; 11560 "advisory: not merge ready", 0.31; cart YELLOW "not merge ready", 0.14. The GREEN re-check shows "no narration returned for this run". Cart remediation: test `tests/test_batongate_cart_total.py`, pytest "6 passed, 0 failed", reason "new test passes, full suite passes, changed lines executed", PYTEST TAIL "...... [100%] 6 passed in 0.01s". The model writes the test fresh each run, so the count varies (later runs: 4 passed with one generated test, 6 with three); `verified` requires 100% added-line coverage, not a fixed count. Never quote a fixed number; show the cart as a recorded clip. The gate times in the table above were measured before commit 75f73f9a, which cut the sandbox step from 11 to 12 s to about 2 s on a canned model. That did not measurably shorten the gate. Measured on this branch on 2026-12-12 by an independent tester: remediation step 8.1 to 8.2 s, whole cart gate 13.0 to 13.3 s via the API and 14.3 to 15.0 s via the UI; pytest passed in both runs.

Metering (`GET /v1/_debug/recent`, newest rows; that endpoint has its own schema and no `stages[]`, so read stages from `/gate` or the Cockpit): cart YELLOW 4 calls, credits 5, 1, 2, 15 (23); GREEN re-check the same; GREEN 16802 credits 0, 5, 2, 15; RED 11560 six calls, credits 0, 0, 0, 0, 3, 16. `served_by` is `local` on all of them (SIE's own label). These runs predate the per-call `model`, `role` and `cost_estimate` fields (measured 2026-12-12: #16802 0.00022381 USD over 4 priced calls, #11560 0.00017145 USD over 5; an estimate, not a bill).

## SRE (`POST /sre/check`, HTTP 200)

| Case | Verdict | Evidence id | Detail |
|---|---|---|---|
| `webhook.yaml` + `services.yaml` + `endpointslices.yaml` (broken) | **RED** | `ev_sre_7cf99aa65636caf7` | `missing_backend`, "service default/guard-svc has no ready EndpointSlice address" (`reason_codes: ["SERVICE_NOT_FOUND"]`), dry-run `applied:false` with `set_failurePolicy = Ignore` and `remove_webhook_after_replacement`. `sre/expected-check.response.json` |
| `webhook.yaml` + `services-fixed.yaml` + `endpointslices-fixed.yaml` | **GREEN** | `ev_sre_522381be5bc5e27a` | no reasons, `reason_codes: []`, `missing_backend:false`, dry-run `actions: []`. `sre/expected-check-fixed.response.json` |
| fixed Services only, or fixed EndpointSlices only | RED | | both files are needed |

Approval through the UI: Approve, ring "120 s", Re-gate returns RED with the same evidence id, then "Approval consumed. A new approval is needed for another re-gate." Both buttons are disabled afterwards. Re-gate cannot go GREEN: the token binds to the same input digest, and approval records consent without changing a verdict. Re-gating a fixed payload with that token returns 403 `approval token binding does not match request`; the fix is checked with a fresh check instead. **Load synthetic sample** loads the broken case: RED `SERVICE_NOT_FOUND`, never GREEN. Evidence ids of SRE checks are a digest of the pasted text, so they can differ between runs (see `sre/README.md`). A replayed token (API only) returns HTTP 403 "approval token already used". After 120 s the page shows EXPIRED and a Reset button.

## Verify (`POST /v1/verify`, recorded in `bundles/EXPECTED.md` by `02-make-bundles.ps1`)

The script takes the newest GREEN and RED gate decisions in the ledger when it runs, so the file names change with every run (shared ledger). Regenerate right before recording.

| File | Result | Failed checks |
|---|---|---|
| `decision-<id>-GREEN.json` (committed: `ev_119d3385b4a5`) | PASS (warn: `signature`, unsigned) | none |
| `decision-<id>-RED.json` (committed: `ev_505d70e52109`, an injected-secret decision, `why: secret`) | PASS (warn: `signature`) | none |
| `decision-TAMPERED.json` | FAIL | `digest`, `verdict-match` |
| `run-evidence-live.json` | PASS | none |
| `run-evidence-FORGED.json` | FAIL | `structure`, `worm-path`, `worm-head`, `evidence-populated` |

"Latest decision bundle" loads the most recent gate decision, whatever its verdict (during the dry run it was the YELLOW cart, then the GREEN re-check). In the video flow it is the GREEN re-check. **Tamper with it** flips the verdict shown in the box (GREEN to RED, or YELLOW to GREEN) and fails on `digest` and `verdict-match`. A BOM-prefixed copy posted straight to `/v1/verify` returns HTTP 400; the page decodes files itself.

## Evals (`GET /v1/evals/latest`, as served)

`mode: live`, `generated_utc: 2026-12-06T03:20:07Z`. Page text: "Live run against SIE Serverless. 2026-12-06T03:20:07Z", MATCHES **34/37**, P50 **3,662 ms**, P95 **5,611 ms** (the submitted report; a 2026-12-12 rerun gave 6,982 ms; the tile counts up: wait about 2 s), TOTAL KNOWN COST "not metered", "37 of 37 rows unmetered". Confusion matrix (expected rows, actual columns, GREEN/YELLOW/RED): GREEN 2/0/0, YELLOW 0/16/3, RED 0/0/16. The three mismatches are `golden-03`, `golden-09`, `golden-28` (expected YELLOW, got RED). The page does not explain "hard cases" and does not mention label corrections; the report header says golden prose rows were relabelled GREEN to YELLOW and the injected-key replay YELLOW to RED. 32 of the 37 rows are one-line synthetic prose and 5 are PR diffs (all 5 match); RED 16/16 stayed RED; the 3 misses were over-blocks. 7 of the 8 `guard:error` rows were real non-safe Qwen3Guard votes (diagnosis 2026-12-12, README Eval section). Say "on our own labelled cases", not "accuracy".

## Earlier raw responses

`diffs/measured/*.json` hold the raw `/gate` responses from 2026-12-06 (diff-text runs). They match the verdicts above.

## Where it fails (3/37)
Source: `evals/prs/live/report.json` (`mode live`, 2026-12-06T03:20:07Z; same rows in `evals/prs/live/report.md`). 34 of 37 match. All three misses are synthetic golden rows, expected YELLOW, actual RED:

| Row | Expected | Actual | Reasons in the report | Why |
|---|---|---|---|---|
| `golden-03` | YELLOW | RED | `guard:error`, `pii_result_malformed`, `input_not_diff_or_python:patch.py` | The input is prose, not a diff. The PII stage returned a malformed result and the guard stage errored, so the gate failed closed to RED. |
| `golden-09` | YELLOW | RED | `guard:error`, `guard_error`, `input_not_diff_or_python:patch.py` | Prose input again. The guard stage errored, and a missing signal is RED. |
| `golden-28` | YELLOW | RED | `guard:error`, `guard_error`, `input_not_diff_or_python:patch.py` | Same as golden-09. |

Reading: the gate was stricter than our label, not looser. The report records no error text for the guard errors, so do not claim a cause beyond the reasons listed. No row labelled RED came back GREEN or YELLOW (confusion row RED 0/0/16). The offline run (`evals/prs/report.json`, no SIE) scores 32/37 with different misses, because its stand-in guard always votes safe (README, section Eval).

## Where the agent loop fails (`agent_loop`)
Not measured in the 2026-12-07 dry run above, and no live agent trace is recorded in the repo yet. These are expected limits of the design. The planner is `Qwen/Qwen3.5-4B` with tool calling, at most 2 read-only tool calls, annotate-only. Run `python scripts/agent_live_proof.py` and read its `KILL TEST` line before the video.
- Weak path diversity: Qwen3.5-4B tends to pick the same first tool on different diffs, so the trace may not differ between a clean and a risky change.
- Trivial agreement: `agreement: true` can just mean the small model proposed the obvious verdict. It is not independent confirmation.
- Skips: a 4B model can time out or return malformed tool calls. The result is `agent_loop: skipped` and the verdict is unchanged. A skip is normal, not an error.
- Recompute can differ from the gate: `python_computed` is now an independent recompute from tool evidence (`recompute_verdict`), and it simplifies the YELLOW rules. On a YELLOW diff the recompute may say GREEN or RED while the gate says YELLOW. That shows as `recompute_matches_gate: false`, and the gate verdict stands. `agreement` only compares the model with the recompute. When `reducer` is `echo_fallback`, the recompute did not run and agreement is trivial.
- Injection case (`injected_16849`, expected RED): the gate must stay RED on the deterministic secret veto. The agent block should show `suppressed: true` with `suppressed_reasons`, and the planner and trace carry `[REDACTED_SECRET]` or `[SUPPRESSED_INSTRUCTION_LIKE_TEXT]` instead of the raw text. Verified offline in tests only. Not recorded on live SIE.
- Falsification checks, not yet measured live: (1) Decisions upgrade: if `advisory.merge_ready` does not differ between PR 16802 and PR 11560 on live responses, there is no signal and we say so. (2) Re-gate cache: zero SIE calls on a hit is proven offline only. If a live repeat of the same head sha burns new SIE calls, the idempotency claim is dead. (3) `eval_harness.py --live --repeat 2`: a case whose verdict or evidence id changes with no code change is flagged `NON-DETERMINISTIC` and nothing is claimed for it.
- No authority: when the agent disagrees, Python wins. The agent cannot upgrade a RED or downgrade a GREEN.
- Dry-run comment log: `would_post` entries (`GET /v1/comments/{evidence_id}`, switch `BATONGATE_COMMENT_LOG`) are a local record. Nothing is posted to GitHub.

## Budget used in this dry run

SIE-reaching gate calls: 7 (of 8). GitHub fetches: 2 PRs (4 requests; quota 60 to 56 including other agents). SRE checks and Verify calls cost no SIE credits.
