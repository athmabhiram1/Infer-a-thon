# Video script: ~90 second cut and 3 minute cut

Everything below was checked against the live stack on 2026-12-06 (API `http://localhost:8001`, web `http://localhost:3200`). Numbers in "say" lines are the measured ones from `EXPECTED-RESULTS.md`. If your live run shows something else, say what the screen shows.

## Tabs to open first (left to right, web port 3200; change the port if yours differs)

| # | URL | Used in beat |
|---|---|---|
| 1 | http://localhost:3200/ | Overview |
| 2 | http://localhost:3200/cockpit | GREEN, RED, YELLOW |
| 3 | http://localhost:3200/sre | SRE |
| 4 | http://localhost:3200/models | SIE proof |
| 5 | http://localhost:8001/v1/models | SIE proof (raw JSON from the API) |
| 6 | http://localhost:3200/verify | Verify |
| 7 | http://localhost:3200/ledger | Ledger |
| 8 | http://localhost:3200/evals | Evals |
| 9 | PowerShell at the repo root, font size large, cleared | optional `03-sie-proof.ps1` |

Have this in the clipboard history or a scratch window **outside the recorded area**: the two PR links (`prs.md`), the cart diff (`Get-Content -Raw demo\diffs\cart-change.diff | Set-Clipboard`), and the forged evidence (`Get-Content -Raw demo\bundles\run-evidence-FORGED.json | Set-Clipboard`).

Do not claim anything these scripts do not show: no "signed" bundles (they are unsigned, the page says so), no USD cost (cost is "not metered"), no "FastAPI returns 200".

---

## 90 second cut

Target 225 words at a calm pace. The waits (4 to 15 s) happen while you speak; cut the cart wait in editing and say so.

| Time | On screen (exact actions) | Voiceover |
|---|---|---|
| 0:00 to 0:07 | **Tab 1 Overview.** Let the headline "A pull-request gate that shows its work." land. Hover nothing. | "BatonGate is a pull-request gate. It asks Superlinked SIE models for signals, and plain Python decides. If a signal is missing, it fails closed." |
| 0:07 to 0:19 | **Tab 2 Cockpit.** Mode "GitHub PR link". Paste `https://github.com/fastapi/fastapi/pull/16802`, **Fetch PR**, **Run gate**. Stamp lands **GREEN**. Point at `why`. | "A real FastAPI pull request, number 16802. SIE models scored it and the gate says GREEN: only low-risk paths changed. Four seconds, with a receipt id." |
| 0:19 to 0:35 | Paste `https://github.com/fastapi/fastapi/pull/11560`, **Fetch PR**, **Run gate**. **RED.** Point at the **first** line of `why[]`: `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738`. Point at the six-station line (policy station red). Point at the **Source** line `fastapi/fastapi#11560 @ e6ed103`. Point at the narration block and its label "advisory, never decides". | "Pull request 11560 adds an OAuth2 helper. The blocking reason comes first: an empty-credential guard is missing at oauth2.py line 738. A deterministic rule decided that, not a model. The narration below is labelled advisory. And the source line pins the exact commit." |
| 0:35 to 0:52 | Mode **Paste diff**. Paste the cart diff, **Run gate** (about 15 s, speak over it). **YELLOW.** Expand **Remediation proposal** (pytest 6 passed). Click **Re-check with proposal**. Result flips to **GREEN**, `why` ends "recheck: verified remediation + full gate not RED". | "A synthetic change with no test: YELLOW, human review. The gate wrote a test in a sandbox, six tests pass, and a fresh full re-check turns it GREEN. A YELLOW can upgrade this way. A RED never does." |
| 0:52 to 0:59 | **Tab 3 SRE.** **Load synthetic sample**, **Check webhooks**. **RED**, finding "service default/guard-svc has no ready EndpointSlice address", dry-run `applied: false`. Do **not** click Approve unless approvers are configured (`README.md`, troubleshooting). | "Same engine on operations: a webhook whose Service was deleted would block every pod. Synthetic inventory, RED, and the dry-run fix applies nothing." |
| 0:59 to 1:09 | **SIE proof (10 s).** Tab 4 Models (3 s). Tab 2, expand a recent decision row to show **Metering** (4 s). Tab 5 raw `/v1/models` JSON (3 s). | "Real SIE calls: six models loaded on SIE Serverless, four on the verdict path. Here is the metering for that last run, credits charged per call, and the same list straight from the API." |
| 1:09 to 1:22 | **Tab 6 Verify.** **Latest decision bundle**, **Verify**: **PASS**, with `signature` shown as a warning. **Tamper with it**, **Verify**: **FAIL** on `digest` (and `verdict-match`). Paste the forged run evidence, **Verify**: **FAIL**. | "Verification trusts the server ledger, not the file. A real bundle passes, flagged unsigned. Change one field and it fails on the digest. A forged run record fails too." |
| 1:22 to 1:27 | **Tab 7 Ledger.** **Verify chain**: **CHAIN VALID**. | "Every decision is a hash-chained ledger row. The chain verifies end to end." |
| 1:27 to 1:33 | **Tab 8 Evals.** Point at the caption, then "34 of 37". | "On our own 37 labelled cases, live against SIE: 34 match. The three misses block more than we labelled, never less." |

Total about 93 s. To land on 90, drop the raw JSON tab (3 s) from the SIE proof.

---

## 3 minute cut (extended)

Same order, more narration and the extra beats. About 430 words.

| Time | On screen | Voiceover |
|---|---|---|
| 0:00 to 0:15 | Tab 1 Overview, slow scroll to "Fails closed" band, back up. | "A merge is a handoff. BatonGate checks the baton before it passes. SIE models give signals; deterministic Python decides. If a model is down, the guard output is unparsed, a secret is in the diff, or the ledger cannot be written, the answer is RED." |
| 0:15 to 0:40 | Tab 2. Paste 16802 link, Fetch PR (card with title, merged, files), Run gate. GREEN. Read `served_by` and latency. | "Paste any public GitHub pull request link. The API fetches the diff itself and gates it. This one is merged, test-only. GREEN in about four seconds. Cost shows 'not metered' because SIE reports credits, not dollars, and we never invent a price." |
| 0:40 to 1:10 | Paste 11560. RED. `why[0]`. Six-station line: stations 1 to 5 passed or skipped as shown, station 6 policy red. Source line with commit. Narration block (advisory). | "Pull request 11560 is open. RED, and the first reason is the blocking one: no guard against an empty credential. Six stations: veto, PII extraction, safety guard, leak scan, route and rerank, policy. The first five are signals, the last is Python rules. The narration is labelled advisory and cannot change the colour. The source line pins repo, number and commit." |
| 1:10 to 1:35 | Paste diff tab, cart diff, Run gate, YELLOW, expand remediation, Re-check, GREEN. | "A synthetic change adds a discount branch with no test. YELLOW. The remediation proposal is verified in a sandbox: new test, six pass, changed lines executed. The re-check runs the whole gate again, and only then does it upgrade. RED is never upgraded." |
| 1:35 to 1:55 | Tab 3 SRE. Load synthetic sample, Check webhooks, RED. **If approvers are configured:** type reviewer id and token (password boxes), Approve (ring counts 120 s), re-gate. **Otherwise** say the approval line and stop at the dry-run. | "The SRE lane checks a webhook against its Services and EndpointSlices. Synthetic, no cluster. The Service is gone, failure policy is Fail, so RED. The fix is a dry run. Applying it needs a second person, with a different identity and a single-use token." (If skipping: "Approval is switched off in this recording; it needs two configured identities.") |
| 1:55 to 2:10 | **SIE proof.** Tab 4 Models: three groups, status chips. Tab 9 terminal: `demo\03-sie-proof.ps1 -ApiPort 8001` (shows the six prewarm models and metering). | "These are the SIE models behind it. Four on the verdict path: GLiNER2 for PII, Qwen3Guard for safety, bge-m3 for leak scan, Qwen3 Reranker 4B for routing. Qwen3.5 and GLiNER2.5 Decide only advise. Status comes from the readiness receipt of a real call, not a hardcoded badge." |
| 2:10 to 2:35 | Tab 6 Verify. Latest decision bundle, Verify, PASS. Tamper with it, Verify, FAIL on digest. Clear, paste forged run evidence, Verify, FAIL. "Run evidence" button, Verify, PASS. | "The Verify page asks the server. The bundle must exist in the ledger and every field must match. Pass. Change a verdict and the digest breaks. A forged run record claiming 999 entries fails the ledger checks. Real run evidence passes. Bundles are unsigned here and the page says so." |
| 2:35 to 2:45 | Tab 7 Ledger. Verify chain. CHAIN VALID. | "And the ledger itself: chain valid." |
| 2:45 to 3:00 | Tab 8 Evals. Read caption exactly, tiles, confusion matrix. | "Evals, as served: live run against SIE Serverless, 2026-12-06 03:20 UTC, 34 of 37 match, median 3.7 seconds, p95 5.6, cost not metered. Some labels were corrected after we saw early results: nine prose rows from GREEN to YELLOW, the injected-key replay from YELLOW to RED. The three misses are rows we labelled YELLOW that came back RED. Nothing labelled RED got through." |

Close card (optional, 3 s, text only): "SIE gives signals. Python decides."

---

## Beat details and what to avoid

**Overview.** The big red stamp and the baton timeline are labelled illustrative. Say "illustrative" if you point at them.

**Cockpit GREEN / RED.** The 4 to 5 second wait is real (four SIE round trips). The baton progress is "indicative" per the page. Do not claim it shows live stage timing. After the result, the six-station line is driven by the API's per-stage results (`stages`).

**YELLOW remediation.** The proposal id is generated each run (`rp_...`). Read it off the page. If the remediation row says "unavailable", the live run did not reproduce the verified proposal; say "remediation pending" and show YELLOW only. Measured on 2026-12-06: it reproduced once (verified, pytest 6 passed) and the re-check returned GREEN once.

**SRE.** `Check webhooks` is always possible. `Approve` needs `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN`, `BATONGATE_BUILDER_ID` (see `sre/README.md`). On the recording machine (2026-12-06) they were not set, so the page shows "Approval disabled". The approve and re-gate path was not exercised in the kit build; dry-run it before showing it, and cut it if it misbehaves.

**SIE proof, honest wording.** `served_by` in decisions is copied from SIE response metadata and currently reads `local` on every call. Do not explain it as a location. Point instead at `credits_charged` and token counts in the metering JSON, which exist only because SIE answered. Say "SIE Serverless" only because `.env` points at it (the README table lists where each model runs). The Models page marks `Qwen3-Reranker-0.6B`, `granite-guardian`, `gliclass` and the 27B remediation model as "not observed": say they are configured but not called in this run.

**Verify.** `signature` is `warn` (unsigned). Never say "signed" or "cryptographically signed". Tamper fails on `digest` and `verdict-match` (checked 2026-12-06). If you load a file from disk, make sure it has no BOM (the page strips it, the raw API rejects it; see README).

**Evals.** Read the caption and numbers off the screen. Do not round 91.89% up. The report is served from the API image (`evals/prs/live/report.json`, `mode: live`, `generated_utc: 2026-12-06T03:20:07Z`). If the page says "Offline run", say so; the offline numbers are 32 of 37 and run no SIE.

## Provenance lines to say once (pick one place)

- "The GREEN and RED pull requests are real FastAPI pull requests, fetched live from GitHub. 'Clean' and 'risky' are our labels, not FastAPI's."
- "The cart change, the SRE inventory and the injected-secret replay are synthetic."
