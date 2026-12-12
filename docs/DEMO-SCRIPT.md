# BatonGate demo: claims with provenance

The timed script with voiceover and clicks is `demo/SCRIPT.md`; the pre-record checklist is `demo/CHECKLIST.md`; every measured outcome is in `demo/EXPECTED-RESULTS.md` (dry runs of 2026-12-06 and 2026-12-07). The 7-minute live cut is in `demo/SCRIPT.md`. This file lists which claim each beat may make and where it comes from.

Keep the URL bar visible. The only claim about a live verdict is the JSON or page that the running API returns. `demo/90sec.sh` prints that JSON as `API returned (not scripted)` and exits 2 with a fallback message instead of inventing a result.

`make demo` is separate: an offline local-policy simulation over three fixtures, not a live SIE or `/gate` demonstration.

## Source legend

- **Verified repository fact:** a statement backed by a checked-in source named below.
- **Measured live result:** a value recorded in `demo/EXPECTED-RESULTS.md` or `evals/prs/live/report.json` with its date.
- **Synthetic / injected replay:** local exercise input (`fixtures/cart/`, `INJECTED-synthetic-fastapi-16849-replay.diff`, `demo/sre/*.yaml`); it is not an upstream PR diff or a claim about upstream behavior. Label it on screen.
- **Illustrative:** a visual aid only. Replace it with a ledger/evidence value before presenting it as measured.

## Setup before recording

```powershell
docker compose up -d --build api       # API on 8000, or set BATONGATE_API_PORT
python scripts/prewarm.py              # needed after every API restart, else /gate answers RED "prewarm readiness receipt missing"
```

Then build and start the web app (`web/README.md`; set `BATONGATE_API_URL` to the API port before `npm run build`) and run `demo\00-preflight.ps1`. Another app may hold port 3000. Never show `.env` or the key. `demo/README.md` lists the default ports (API 8000, web 3000) and troubleshooting.

On `/gate` the live path calls `extract()` (gliner2), `chat_completions()` (Qwen3Guard), `encode()` (bge-m3 leak scan) and `score()` (Qwen3-Reranker-4B). Narration (Qwen3.5-4B) and decide (GLiNER2.5-Decide via `/v1/decisions`) are advisory and never change the verdict. Remediation (Qwen3.8-27B-FP8) runs in a sandbox on YELLOW only. All six prewarmed models were measured live on 2026-12-06.

## Beats and provenance rules

| Beat | What to show | Provenance rule |
|---|---|---|
| Overview | `/` with the fail-closed band | Verified repository fact. |
| GREEN | Cockpit, PR link fastapi/fastapi#16802: GREEN, `ev_119d3385b4a5`, 4,398 ms when measured | Measured live result. Read the verdict the page returns; do not preannounce it. The diff is a real upstream diff and "clean" is our label. |
| RED | Cockpit, PR link fastapi/fastapi#11560: RED, `why[0]` is `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738`, source line with head sha | Measured live result. Say exactly: "guard missing from fetched code." This is a static finding in the fetched diff. Do not claim a live 200 for an empty Bearer token and do not say upstream contains the synthetic payload. Pin to the head sha shown on screen; an open PR's head can move. |
| YELLOW then GREEN | Cockpit, paste `demo/diffs/cart-change.diff` (synthetic): YELLOW, remediation row (status verified, pytest passed; the count varies), then re-check: GREEN. Show as a recorded clip | Measured live result on synthetic input. Only a YELLOW can upgrade, after a sandbox-verified test and a fresh full re-check. A RED cannot. When no verified candidate exists, show the pending/unavailable state and do not claim remediation worked. |
| Injected | Paste the INJECTED replay: RED, `secret`. Separately, a diff with only an injection phrase: RED, `injection`, decided before any guard vote (only the advisory narrator runs) | Label it **SYNTHETIC / INJECTED** on screen. Policy order is size, NFKC, secrets, injection, SIE votes, so a diff with both returns `secret` only. |
| SRE | `/sre`, **Load synthetic sample** (the broken case), check: RED `SERVICE_NOT_FOUND`, dry-run `applied:false` | Synthetic YAML, no cluster. The sample is never GREEN. Approval ran through the UI on 2026-12-07 with `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID` and `BATONGATE_APPROVER_TOKEN` set; show it only if they are set, otherwise say it is unavailable. Order: RED, approve, re-gate the same input (still RED), apply the fix, fresh check (GREEN). Re-gating a fixed payload with the old approval returns 403. Never show the token. |
| SIE proof | `/models` page, a metering row, raw `/v1/models` JSON | Six models read `loaded`; the other configured models read `not_observed`; do not say they ran. `served_by` is SIE's own label (`local` on Serverless calls); do not explain it or treat it as a location, point at `credits_charged`, token counts and the per-call model and role. |
| Verify | `/verify`: real bundle PASS, tampered bundle FAIL on `digest` and `verdict-match`, forged run evidence FAIL | Measured live result (`demo/bundles/EXPECTED.md`). cosign signing is not enabled, so the `signature` check is a warning; do not say "signed". The ledger is the trust root. |
| Ledger | `/ledger`, Verify chain: CHAIN VALID | Quote only an entry count you read off the page. |
| Evals | `/evals`: 34 of 37 on our own labelled cases, live (2026-12-06T03:20:07Z), p50 3,662 ms, p95 5,611 ms (a 2026-12-12 rerun gave p95 6,982 ms; lead with p50). 32 rows are synthetic prose, 5 are diffs. 0 RED-labelled rows passed | Labels are ours, partly synthetic, some corrected. Say "on our own cases", not "accuracy". The offline 32/37 is not an SIE ablation. Cost reads "not metered". |

The terminal alternative is `bash demo/90sec.sh`, which gates the four real or injected diffs in `demo/diffs/` (about 4 SIE runs) and prints the raw responses. The injected payload is labelled `SYNTHETIC / INJECTED replay payload` in its output.

## Verified FastAPI fact boundary

The fetched #11560 diff adds an `OAuth2ClientCredentials` helper whose `__call__` returns the parsed bearer parameter without checking that it is non-empty. The supported wording is exactly **"guard missing from fetched code."** It does not establish a live HTTP response or status. `scripts/repro_empty_bearer.py` may check current upstream behavior when network access is available; report its actual output separately from the static diff finding.

## Cost, readiness, and redaction

- Do not display a readiness score, `loaded` state, Retry-After, cost, or counterfactual value unless the displayed live API/evidence record supplies it.
- Do not present a dollar figure as billed. SIE reports credits and `cost_usd` is null. `cost_estimate` is a labelled list-price estimate (tokens x published price); call it an estimate.
- Render secrets as `[REDACTED]`; do not paste a fixture secret into the HUD or speaker notes.
- Narration may explain what the verdict means. Do not attribute a verdict to narration; it is labelled "Narration, advisory, never decides".

## Fallback

Before presenting, set `REPLAY_URL` to a prepared recording. If `/healthz`, a gate call, or the API fails, `demo/90sec.sh` exits with status 2 and prints the recording location. A RED with a `guard:` error is either SIE not answering or a real non-safe guard vote (the reason string cannot tell which; fail-closed, not a finding): check `/healthz`, prewarm again and retake. Say: "The live API is unavailable; I am switching to the labeled recording." Do not say the recording has the same hashes or verdicts unless its evidence bundle proves that statement. If the GitHub quota (60 per hour without `GITHUB_TOKEN`) is exhausted, paste `demo/diffs/fastapi-16802-clean.diff` or `fastapi-11560-risky.diff` into the Paste diff tab (same verdicts).

## Judge answers

**Does the LLM decide?** No. The SIE guard returns a constrained safety signal; Python validates it and applies deterministic vetoes to choose the verdict. Narration and decide are advisory and cannot change it. A verified remediation can only enable a re-check, which is a full gate run.

**Did FastAPI return 200 for an empty Bearer token?** We do not claim that. The fetched #11560 code has no empty-token check; say "guard missing from fetched code."

**Is the bundle signed?** No. cosign signing is not enabled, so bundles use the unsigned fallback and `/v1/verify` reports a `signature` warning. The server ledger is the trust root.

**Is the dollar figure a bill?** No. `credits_debited` is the billed evidence. `cost_estimate` is tokens x Superlinked's published list prices, labelled `list_price_equivalent`.

**Where did that number come from?** If it is not on the displayed ledger or evidence record, or in `demo/EXPECTED-RESULTS.md`, it is illustrative and should not be used as a measurement.
