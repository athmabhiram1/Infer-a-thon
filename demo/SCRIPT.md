# BatonGate video script: 90-second cut and 3-minute cut

Dry-run: 2026-12-07 18:24 to 18:45 local (UTC+5:30, that is 12:54 to 13:15 UTC), API `http://localhost:8000`, web `http://localhost:3000`, SIE Serverless, Playwright at 1440x900, Light theme. Every on-screen string below was read from the live DOM. Timings are wall-clock from a click to the result being on screen.

Story arc: **hook** (the 2:47 AM merge) → **problem** (green checks that do not read the change) → **solution** (SIE gives signals, Python decides, fails closed, a receipt for every verdict) → **proof** (SIE calls, credits, ledger, verify) → **trust** (tamper and forgery fail) → **close**.

Ports: the scripts and this file use the defaults, API 8000 and web 3000. If either is taken, pass `-ApiPort`/`-WebPort` to the scripts (for example 8001 and 3200) and change the tab URLs below.

## Claims box

| You can safely say | Do not say |
|---|---|
| SIE models give signals, deterministic Python decides, a missing signal is RED. | "The model decided." The narration block says "advisory, never decides". |
| The model picks the order of read-only checks, Python picks the verdict (agent triage sidecar, annotate-only, max 2 tool calls). Say the order differs per diff only if `KILL TEST` from `scripts/agent_live_proof.py` says True and you show both traces. | That the agent decided, found the issue, or can change a verdict. That the agent loop is live-verified (it is not recorded yet). That the dry-run comment log posts anything: it posts nothing. |
| Four SIE models are on the verdict path: GLiNER2 (PII `extract`), Qwen3Guard (safety `chat_completions`), bge-m3 (leak scan `encode`), Qwen3-Reranker-4B (route `score`). Two more are advisory: Qwen3.5-4B narrates, GLiNER2.5-Decide advises. | That the five-model "configured" list all ran. The Models page marks Qwen3-Reranker-0.6B, granite-guardian, gliclass and the 27B remediation model "NOT OBSERVED" (not in the prewarm set). |
| The injected-secret case is RED because a Python rule vetoed it. SIE only narrates it. | "SIE caught the secret." The veto runs before any model verdict. |
| Metering shows `credits_charged` per call. Cost reads "not metered" because SIE reports credits and we do not invent a price. | A dollar cost. Any claim that `served_by` proves where a model ran: it reads `local` on every call and is copied from SIE metadata. |
| Bundles are verified against this server's hash-chained ledger. The page flags them as unsigned. | "Signed", "cosign", or "tamper-proof". The trust root is this API's ledger (the page says so). |
| The GitHub PRs are real FastAPI PRs, fetched live. "Clean" and "risky" are our labels. | That FastAPI returns 200 for an empty bearer token. It is a static finding in the fetched diff. |
| The cart change and the SRE inventory are synthetic. The re-gate re-checks the same inventory. | That the SRE check touched a cluster, or that Re-gate shows the fix worked. |
| "34/37 on our own labelled cases, live against SIE Serverless", exactly as the Evals page shows it. The labels are ours, partly synthetic. Some were corrected after early runs (report header, not on the page). | "91.9 percent accuracy" as a general claim. An explanation of "hard cases": the page does not state one. |
| The service is a local Docker stack. | "Production", "deployed", "in use at a company". |

## 15-second judges' checklist (put it on the closing card or read it in the description)

| Organizer requirement | Where it is shown | Beat |
|---|---|---|
| The code calls SIE | Cockpit stations line (PII extract, Safety guard, Leak scan, Route and rerank) and the Models page "Code path" column (`src/gate/sie_client.py`, `src/freezer/leak.py`, `src/gate/freeze_leak.py`, `src/gate/narrate.py`, `src/gate/decide.py`, `src/agent/llm.py`) | 90 s: beats 2 and 6. 3 min: beats B and F |
| The README lists the SIE models and where they are used | Root `README.md`, section "SIE model use": role, model id, SIE call, code path, on-the-`/gate`-path column | 90 s: beat 6 (2 s). 3 min: beat F |
| The video shows SIE working | Live gates with `LATENCY_MS` about 4,000 ms, the Metering JSON (`credits_charged` per call), `03-sie-proof.ps1` and the Models page statuses | 90 s: beats 2 to 6. 3 min: beats B to F |

---

## Before you press record

1. `demo\00-preflight.ps1` must end with "All checks passed".
2. Do one throwaway gate run first so the first recorded run is not cold (see `README.md`, "Recording day").
3. Tabs, left to right: `/` · `/cockpit` · `/sre` · `/models` · `/verify` · `/ledger` · `/evals`, plus a terminal outside the frame with the clip helpers (`demo\04-clip.ps1`).
4. Clipboard order for the video: `PrGreen`, `PrRed`, `CartDiff`, `SreServices`, `SreSlices`, `Forged`. Run `demo\04-clip.ps1 -What <name>` just before each paste, or use Windows clipboard history (Win+V).
5. For the SRE approve step, your `.env` needs `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` (see `sre/README.md`). The approver token is your `BATONGATE_APPROVER_TOKEN` value: type it into the password box. It must never be on screen in clear text.

---

# 90-second cut

Hard budget: 90 s on screen, about 230 words of voiceover (150 wpm), one line per on-screen action. "Measured" is the dry-run wall-clock. Waits longer than the beat's budget are **cut** in editing.

| # | Time | Page | On-screen action | Measured | Voiceover |
|---|---|---|---|---|---|
| 1 | 0:00 to 0:12 | `/` | Hold on the heading "A pull-request gate that shows its work." Do not scroll. | page 0.8 s | "2:47 AM. The merge queue is green: three checks passed, and a bad auth change got through anyway. BatonGate checks the change itself. Superlinked SIE models give signals, plain Python decides, and a missing signal fails closed." |
| 2 | 0:12 to 0:22 | `/cockpit` | Mode "GitHub PR link". Paste `https://github.com/fastapi/fastapi/pull/16802`, **Fetch PR**, **Run gate**. **GREEN** stamp, then the six-station line (all six passed). | fetch 0.2 s (cached) or 2.3 s (new PR); gate 4.5 s (`LATENCY_MS` 4,065 to 4,228) | "Paste a real FastAPI pull request link. Four SIE calls, about five seconds. GREEN, all six stations passed, and a receipt id." |
| 3 | 0:22 to 0:36 | `/cockpit` | Paste `https://github.com/fastapi/fastapi/pull/11560`, **Fetch PR**, **Run gate**. **RED.** Point at the first line under WHY (`auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738`), the red policy station, then "Source: fastapi/fastapi#11560 @ e6ed103". | fetch 0.1 to 2.9 s; gate 4.5 s (`LATENCY_MS` 4,287 to 4,326); leak scan shows skipped | "Another pull request, adding OAuth2 code. RED, and the blocking reason comes first: no empty-credential guard, oauth2.py line 738. A Python rule decided that. The narration is advisory. The source is pinned to a commit." |
| 4 | 0:36 to 0:48 | `/cockpit` | Mode **Paste diff**, paste the cart diff, **Run gate**: **YELLOW**. Click the button **Remediation proposal verified** (pytest "6 passed, 0 failed"). Click **Re-check with proposal**: **GREEN**, banner "Re-check of ev_f090c0d10628, which was YELLOW." | gate 12.8 to 14.3 s (**cut** to 2 s; once 31 s in an API run); expand 0.5 s; re-check 5.5 s (`LATENCY_MS` 4,194) | "A change with no test is YELLOW. The agent writes a test in a sandbox, six tests pass, and a full re-check turns it GREEN. It finishes the job, with receipts." |
| 5 | 0:48 to 1:02 | `/sre` | **Load synthetic sample**, **Check webhooks**: **RED**, "DRY-RUN FIX . APPLIED: FALSE". Type approver id and token (password boxes), **Approve (single use)**, **Re-gate**: "Approval consumed". Paste the fixed Services and EndpointSlices boxes, **Check webhooks**: **GREEN**, "Nothing to approve." | check 0.2 to 0.4 s; approve 1.5 s; re-gate 0.2 to 2.5 s (still RED); fixed check 0.1 s. Record as its own take, speed up | "The same engine checks operations. A webhook whose Service is gone is RED. The fix is a dry run, and a second person approves it once. Restore the Service, and the check is GREEN." |
| 6 | 1:02 to 1:10 | `/cockpit` | Click the top row in Recent decisions (the GREEN re-check): METERING JSON, four calls, `credits_charged` 5, 1, 2, 15 (read your own numbers off the screen; they vary by run). Cut to the root README "SIE model use" table for 2 s. | expand 0.6 s | "Proof it is SIE: four metered calls on that decision, credits charged on each. The README lists every model and where it is called." |
| 7 | 1:10 to 1:20 | `/verify` | **Latest decision bundle**, **Verify**: PASS. **Tamper with it**, **Verify**: FAIL on "Payload digest". Click in the box, `Ctrl+A`, paste the forged run evidence, **Verify**: FAIL. | load + verify 0.5 to 2 s; tamper 0.4 s; forged under 2 s | "A real bundle verifies against the ledger. Change one field and it fails on the digest. A forged run record fails too." |
| 8 | 1:20 to 1:26 | `/ledger`, `/evals` | **Verify chain**: CHAIN VALID. Then `/evals`: let the tiles finish counting, point at "34/37". | chain 0.8 s; evals 0.6 s | "The chain verifies end to end. On our own 37 labelled cases, 34 match." |
| 9 | 1:26 to 1:30 | `/` or a text card | Hold. | | "SIE gives signals. Python decides." |

Voiceover total: 224 words (counted from the quoted column), about 90 s at 150 wpm with the waits cut.

---
# 3-minute cut

About 390 words of voiceover (counted from the quoted blocks), paced at about 130 wpm so there is room to point at things. Same order as the 90-second cut, with the extra beats.

## Beat A, hook and promise (0:00 to 0:20) · `/`

Action: heading on screen. Slow scroll to the "Fails closed" band ("Missing signal, blocked merge."), back up.
Say:
> 2:47 AM. Three green checks, and a bad auth change got through. Green checks tell you the pipeline ran, not what changed. BatonGate reads the change. SIE models give signals, plain Python decides, a missing signal fails closed, and every verdict leaves a receipt.

If slow: the Overview loads in under a second. If it shows "API offline", run `00-preflight.ps1`.

## Beat B, GREEN pull request (0:20 to 0:40) · `/cockpit`

Action: mode **GitHub PR link**, paste fastapi#16802, **Fetch PR** (card: "Fetched fastapi/fastapi pull request 16802, diff 3.8 KiB", title "Bump Sentry SDK to 3.0.0", MERGED), **Run gate**.
Expect: **GREEN**, `ev_119d3385b4a5`, "Source: fastapi/fastapi#16802 @ f8f8283", WHY `lockfile_hunks_elided:1`, `low_risk_paths_only`, `touches_lockfile`, `touches_tests`. All six stations passed. LATENCY about 4,100 ms. Gate wall time 4.5 s.
Say:
> Paste any public GitHub pull request link. The API fetches the diff and runs six stations: a Python veto, PII extraction, a safety guard, a leak scan, route and rerank, and the Python policy. GREEN in about five seconds. Cost reads not metered, because SIE reports credits.
Do not mention `served_by`.
If slow: after 10 s keep talking about the stations. After 30 s stop and run preflight.
If GitHub rate-limited: paste `demo\diffs\fastapi-16802-clean.diff` in **Paste diff** and say it is the same diff.

## Beat C, RED pull request (0:40 to 1:10) · `/cockpit`

Action: paste fastapi#11560, **Fetch PR** ("Implement `OAuth2ClientCredentials` class", open), **Run gate**.
Expect: **RED**, `ev_aaa44a46000c`. First WHY line `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738`, then "deterministic rule; human review still required", `pii_redacted`, `auth_surface_changed`. Stations: veto, PII, guard and route passed; **leak scan skipped**; **policy failed**. "Source: fastapi/fastapi#11560 @ e6ed103" (an open PR can move: say what the screen shows). Narration block "Narration, advisory, never decides", chip "advisory: not merge ready".
Say:
> Pull request 11560 is open and adds an OAuth2 class. RED, and the blocking reason comes first: no guard against an empty credential at oauth2.py line 738. A deterministic rule decided that. The leak scan is skipped on this run, and the policy station is the red one. The narration is advisory and cannot change the colour. The source line pins the commit.

## Beat D, YELLOW to GREEN (1:10 to 1:35) · `/cockpit`

Action: mode **Paste diff**, paste the cart diff, **Run gate**. Wait (say the line below, cut the wait). YELLOW `ev_f090c0d10628`, WHY `route:quarantine margin:0.00`, `source_changed_without_tests`, "remediation proposal verified in sandbox: POST /gate/recheck to confirm". Click the button **Remediation proposal verified**: status verified, test_file `tests/test_batongate_cart_total.py`, pytest "6 passed, 0 failed", reason "new test passes, full suite passes, changed lines executed". Click **Re-check with proposal**. Banner "Re-check of ev_f090c0d10628, which was YELLOW.", **GREEN** `ev_9a65fa56c438`, WHY ends "recheck: verified remediation + full gate not RED". Do not mention narration on this GREEN (the panel reads "no narration returned for this run").
Expect: gate 12.8 to 14.3 s (up to 30 s; the advisory stage can hit its 20 s cap). Re-check 5.5 s.
Say:
> A synthetic cart change adds a discount branch with no test. YELLOW. The agent writes a test in a sandbox, six tests pass, and the changed lines run. Re-check runs the whole gate again, and only then does it turn GREEN. A RED never upgrades.
If the remediation row says unavailable: say "remediation pending", stay on YELLOW, move on. Proposals live in API memory and are lost on a container restart.

## Beat D+1 (optional), agent triage trace (30 to 40 s, inserted after D) · `/cockpit`
Slot: after Beat D, before Beat E. The cockpit is already on screen, so this is a cut, not a reshoot. 3-minute cut only; it adds nothing to the 90-second cut. Skip it if the row reads `skipped` or you are short on time. The beat times for E to H below are the times without it. Including D+1 pushes the cut past 3:00 unless you trim (trim order at the end of this cut).
Before recording: run `python scripts/agent_live_proof.py` and read its last line, `KILL TEST: tool orders differ across cases = True|False`. It saves per-case traces under `runs/<UTC timestamp>/`. That line decides which voiceover you may use. No live trace is recorded in the repo yet.
Planner: Qwen3.5-4B through SIE `chat_completions` with tool calling, chosen from a summary of the change, at most 2 read-only tool calls, annotate-only (`src/agent/triage.py`).

| Shot | On screen | Say |
|---|---|---|
| D+1a (about 15 s) | The agent trace row on the gate result for diff 1, then for diff 2 (for example the clean PR 16802 and the risky PR 11560), tool names visible. | **If KILL TEST is True:** "Same gate, different path. On the clean change the model checked [tools from the trace]. On the risky change it checked [tools from the trace]. The model picked the checks." Read the real tool names off the screen. **If False or not run:** "A small model picked up to two read-only checks after the verdict was set. Here is what it looked at." Do not say the order differs. |
| D+1b (about 15 s) | `agent_proposed`, `python_computed`, `agreement` on the row. Show a disagreement only if one actually occurred in a recorded run. | **Agreed:** "The model proposes, Python disposes. Here they agreed, and agreement can be trivial." **Disagreed (only if shown on screen):** "Here the model proposed a different verdict. Python's answer stood." Close with: "The model picked the path. Python picked the verdict." |

Do not say the agent "decided" or "found" the issue. Do not claim a RED was upheld by a veto against the model unless the row shows that disagreement.
Fallback lines:
- Planner skipped, bad JSON, timeout or 503: "Planner skipped, deterministic verdict stands. That's fail-closed."
- Evidence truncated (`observation_truncated`): "Evidence truncated, verdict still Python's."
- The two traces look the same: say only "the model picked up to two checks", cut D+1a to one trace and move on.
- Disagreement looks like a bug: "The model picked the path. Python picked the verdict."
- Questions about writing to GitHub: "Dry run only. The comment log records what would be posted (`GET /v1/comments/{evidence_id}`) and posts nothing." Optional MCP is documented in `docs/MCP.md`; it is not part of the video.

## Beat D+2 (optional), different paths, same guardrail (30 to 40 s, after D+1) · `/cockpit`
Slot: after Beat D+1, cockpit already on screen. 3-minute cut only. Skip it unless a recorded live run shows what you are about to say. It adds 30 to 40 s, so trim it before D+1 if you run over 3:00.
Before recording: run `python scripts\agent_live_proof.py` (or `python scripts\eval_harness.py --live --agent-loop on`) and open the traces under `runs/<UTC timestamp>/`. Nothing below is recorded yet. Every claim depends on what those traces show.
| Shot | On screen | Say |
|---|---|---|
| D+2a (about 15 s) | Clean PR 16802 trace on the left and risky PR 11560 trace on the right, tool names visible. | **Only if the tool orders differ in the live run:** "Same gate, different path. The model chose different checks on each change." Read the real tool names off the screen. **Otherwise:** "The model picked up to two read-only checks on each change." Do not say the paths differ. |
| D+2b (about 15 s) | The risky change's row: `agent_proposed`, `python_computed`, `gate_verdict`, `recompute_matches_gate`, `agreement`, `reducer`. | **Only if the live row shows a disagreement** (for example the model proposed GREEN and Python held RED): "On the risky change the model proposed [value on screen]. Python recomputed [value on screen] and the gate stayed RED. Dry run only, nothing posted." **Otherwise:** "The model proposes, Python disposes. Here they agreed, and agreement can be trivial." If `reducer` reads `echo_fallback`, say so and make no claim about independence. |
Close with: "The model picked the path. Python picked the verdict." Do not say the agent decided or found the issue. Do not say a disagreement happened unless it is on screen.

## Beat E, SRE lane (1:35 to 2:05) · `/sre`

Action: **Load synthetic sample**, **Check webhooks**. RED, `ev_sre_2c990e0923f10684`, "service default/guard-svc has no ready EndpointSlice address", "DRY-RUN FIX . APPLIED: FALSE": `set_failurePolicy = Ignore`, `remove_webhook_after_replacement (applied: false)`. Type the approver id and token into the two password boxes, **Approve (single use)** (ring: 120 s), **Re-gate**: "RE-GATE RESULT" still RED, "Approval consumed. A new approval is needed for another re-gate." Now the fix: Services box `Ctrl+A`, paste `services-fixed.yaml`; EndpointSlices box `Ctrl+A`, paste `endpointslices-fixed.yaml`; **Check webhooks**: **GREEN**, `ev_sre_6633a0d0073b216f`, "Nothing to approve. Every webhook checked has a ready backend."
Measured: check 0.2 to 0.4 s, approve 1.5 s, re-gate 0.2 to 2.5 s, fixed check 0.1 s. No SIE call in this lane.
Say:
> The SRE lane checks a webhook against its Services and EndpointSlices. Synthetic, no cluster. The Service is gone and the failure policy is Fail, so RED, with a dry-run fix that applies nothing. Approval needs a second person: single use, 120 seconds. Re-gate re-checks the same inventory, so it stays RED. The real fix is restoring the Service: paste it, check, GREEN.
If approval says "Approval disabled" (503): the approver variables are not in the container. Skip approve and re-gate; keep RED then the fixed GREEN.
If the approval expires: the page shows EXPIRED and a **Reset** button. Press Reset and Approve again.

## Beat F, SIE proof (2:05 to 2:25) · `/cockpit`, `/models`, terminal

Action: Cockpit, click the top Recent decisions row: METERING JSON, four calls, `credits_charged` 5, 1, 2, 15, `served_by: local` (do not explain it). Tab `/models`: three groups ("Called on every /gate request", "Called by scripts or advisory", "Configured, not yet called"), the four verdict-path models LOADED. Terminal: `demo\03-sie-proof.ps1`: six prewarm models, recent runs "SIE calls metered=4 credits_debited=23". README: "SIE model use" table.
Name each call, in this order:
1. `fastino/gliner2-large-v1`: `extract()`, PII spans (`src/gate/freeze_leak.py`).
2. `Qwen/Qwen3Guard-Gen-4B`: `chat_completions()`, safety classification (`src/gate/sie_client.py`).
3. `BAAI/bge-m3`: `encode()`, leak-scan embeddings (`src/freezer/leak.py`).
4. `Qwen/Qwen3-Reranker-4B`: `score()`, route candidates (`src/gate/router.py`).
5. Advisory only: `Qwen/Qwen3.5-4B` `chat_completions()` narrates; `fastino/GLiNER2.5-Decide` `POST /v1/decisions` gives the merge-ready opinion.
6. On YELLOW only: `Qwen/Qwen3.8-27B-FP8` `chat_completions()` proposes the test (`src/agent/remediate.py`). The Models page marks it NOT OBSERVED because the prewarm does not include it.
Say:
> Now the SIE part, by name. GLiNER2 extracts PII. Qwen3Guard classifies safety. bge-m3 embeds for the leak scan. Qwen3 Reranker scores the route. Those four give the signals. Qwen3.5 and GLiNER2.5 Decide only advise, and a 27 billion parameter model writes the test. Each decision records the credits SIE charged.
If the terminal output is empty ("the API restarted"), run one gate first.

## Beat G, trust (2:25 to 2:57) · `/verify`, `/ledger`

Action: `/verify`: **Latest decision bundle** (the last gated decision, the GREEN re-check), **Verify**: "PASS: verified against the server-side WORM ledger (1 warning(s))", `warn: Signature envelope`. **Tamper with it**: "Edited in this box: verdict changed GREEN -> RED." (it flips whatever the verdict is), **Verify**: "FAIL: 2 check(s) failed: digest, verdict-match", "Payload digest recomputed on the server: recomputed digest differs from payload_digest: the bundle was altered". Click in the box, `Ctrl+A`, paste the forged run evidence, **Verify**: "FAIL: 4 check(s) failed: structure, worm-path, worm-head, evidence-populated". **Run evidence**, **Verify**: "PASS: verified against the server-side WORM ledger". `/ledger`: **Verify chain**: "CHAIN VALID", entries and head shown. `/evals`: wait for the tiles to finish counting. "Live run against SIE Serverless. 2026-12-06T03:20:07Z", MATCHES "34/37", P50 3,662 ms, P95 5,611 ms, "not metered / 37 of 37 rows unmetered", the confusion matrix (GREEN 2/0/0, YELLOW 0/16/3, RED 0/0/16).
Measured: load and verify 0.5 to 2 s, tamper 0.4 s, forged and run evidence under 2 s each, chain 0.1 to 0.8 s, evals 0.6 s.
Say:
> Verification asks the server, not the file. A real bundle passes, flagged unsigned. Change one field and the digest breaks. A forged run record fails the ledger checks. Real run evidence passes. The chain is valid. And our own evaluation, live against SIE Serverless: 34 of 37 labelled cases match. The labels are ours, and some were corrected after early runs. Nothing labelled RED got through.

## Beat H, close (2:57 to 3:00)

Hold on a text card: "SIE gives signals. Python decides. Every verdict leaves a receipt."
> SIE gives signals. Python decides. Every verdict leaves a receipt.

Trim order if you run over 3:00: Beat D+2 first, then Beat D+1, then the run-evidence PASS and the confusion matrix in beat G, then the terminal in beat F.

---

## Fallbacks in one place

| Symptom | Line to say and action |
|---|---|
| Any gate beyond 10 s | Keep talking about the stations. Past 30 s: stop, `00-preflight.ps1`, retake. |
| RED with `guard:error`, or "prewarm readiness receipt missing" | "That is the designed fail-closed behaviour." Run `demo\01-start.ps1` (prewarm), retake. Never present it as a finding. |
| GitHub rate limit | Paste `demo\diffs\fastapi-16802-clean.diff` or `fastapi-11560-risky.diff` in **Paste diff**. Say "same diff, pasted". |
| Cart remediation unavailable | Say "remediation pending", stay on YELLOW. |
| SRE "Approval disabled" | Skip approve and re-gate. Show RED, then the fixed GREEN. |
| Verify PASS file shows FAIL on `ledger-entry` | The ledger was reset. `demo\02-make-bundles.ps1`. |
| Evals says "Offline run" | Say so. Offline numbers are 32 of 37 and run no SIE. |

## Provenance lines (say once)
- "The GREEN and RED pull requests are real FastAPI pull requests, fetched live from GitHub. Clean and risky are our labels."
- "The cart change, the SRE inventory and the injected-secret replay are synthetic."
