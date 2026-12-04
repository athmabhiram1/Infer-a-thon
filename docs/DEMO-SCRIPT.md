# DEMO SCRIPT — 90 seconds, BatonGate (Track 2)

Cockpit: `ui/cockpit.html` served by the API (or opened against a stub
`/v1/_debug/recent` JSON). Keep the URL bar visible the whole time.
One rule for the room: **the LLM only narrates — it never decides the verdict.**

> **Presenter's first line:** "2:47 AM. Deploy window. Three tools already failed us
> tonight — the chatbot gate that says everything looks fine, the linter gate that
> only knows taint rules, and the autopilot agent that fixes things with no proof.
> BatonGate is the handoff check that actually reads the code."

## The three contenders (name the pattern, never the vendor)

| Contender | What it does | How it fails tonight |
|---|---|---|
| The chatbot gate | LLM reads the diff, writes "LGTM" | Approves the auth bypass — fluent, wrong |
| The linter gate | Taint rules + coverage thresholds | Holds the safe rename for a coverage number; waves the 1-line bypass (no rule for `verify_otp`) |
| The autopilot agent | Frontier model rewrites code, opens PR | Fixes `cart_total` with a test that passes while the hole stays (hidden-failure class); no receipts, surprise bill |

BatonGate's answer to all three: deterministic Python decides, SIE senses
(rerank/classify/extract/guard), every verdict carries evidence + cost.

## Beats (the night unfolds)

| Time | What's on screen | Presenter says | Slop-killer line |
|---|---|---|---|
| 0:00–0:15 READY + GREEN | Zone A: green **LOADED 92/100** badge, model digests, Retry-After "—". Scan enabled. Scan fastapi#16802 (merged Sentry SDK 3.0.0 bump + telemetry test fix, +15/-6, human test-fix PR, zero core-logic risk) → **SHIP**. | "Gate is warm — no cold 503 on camera. A real merged upstream PR: Sentry bump plus its telemetry fix. The linter gate would hold this for a coverage number. The call graph says safe — SHIP." | "Same diff, same answer, every run — deterministic, not vibes." |
| 0:15–0:35 RED | Scan fastapi#11560 (OPEN OAuth2ClientCredentials PR, +318/-0): new auth helper WITHOUT the empty-Bearer guard this project already learned it needs (Discussion #15192 documented it, #15220 fixed the siblings — the new class lacks it) → **BLOCK**, secret `[REDACTED]`. Flip rerank **OFF→ON**: margin widens, top-1 flips to the auth file, counterfactual $ drops (figures read live from the ledger). | "One PR. New auth code, no empty-token guard. The chatbot gate read this and said 'looks fine' — fluent, wrong. BatonGate traced the auth surface and the missing guard pattern. BLOCK — and rerank is what surfaced it. Note exactly what we claim: the guard is missing from the fetched code — we are not asserting a live 200, the harness tests that separately." | "One PR beat the whole dashboard. The graph knew; line count didn't." |
| 0:35–0:55 YELLOW→GREEN | `cart_total()` missing coverage → HOLD. Agent drafts test in sandbox → pytest passes → re-gate **GREEN**. Show sandbox dir + test output + linked GREEN row. | "A dashboard stops here with a yellow badge. BatonGate's agent wrote the missing test in a sandbox, pytest passed, re-gate GREEN. The autopilot agent would have done this with no proof and a surprise bill — here's the test, the log, and the $0.0004." | "BatonGate doesn't just say NO — it finishes the job and proves it." |
| 0:55–1:15 SRE | `webhook_deleted.yaml` → EndpointSlice shows the endpoint gone, nothing references the receiver → **RED (dangling)** → dry-run fix → single-use approval → re-gate **GREEN**, linked WORM entries. | "Same night, different pager. The dashboard said healthy — the endpoint is gone and nothing references the receiver. Dry-run, approve once, GREEN. The outage the dashboard called healthy." | "Two lanes, one ledger. Every merge is a handoff — BatonGate checks the baton." |
| 1:15–1:30 PROOF | Evidence card (eval_id, leak, guard score, cost, diff sha) → **Copy bundle** → `make verify` prints same hashes. Close line ↓ | "Eval id, leak status, guard score, cost, diff sha — copy the bundle, it matches the ledger. Four decisions, one ledger, zero hand-waving." | *"Three tools failed us tonight. One gate held the handoff. Same diff, same answer, every run."* |

Calibration curve (Zone C) + WORM ticker (Zone D) stay visible throughout as
persistent proof furniture — point at the lock-sha caption during RED, click
**Verify chain** during PROOF. If the 90s clock runs tight, CALIB becomes a
one-liner ("thresholds locked, hash-pinned") and WORM verify runs under PROOF.

## Fallback line (say it, don't stall)

> "Live is warming — rolling the pre-recorded tab: *replay from 2 min ago, same job_id.* Same hashes, same verdicts."

Keep a second tab open with the recording before you start. Switch, don't debug.

## Recording checklist

- [ ] URL bar visible in every shot (proves real app, not slides)
- [ ] One full pass in a narrow/mobile viewport — zones stack A→verdict→B→C→D→E
- [ ] No raw secrets on screen — leaks render as `[REDACTED]` (check the RED row)
- [ ] 1 BLOCK + 1 SHIP + 1 agent-fixed GREEN visible on camera
- [ ] Toggle flip captured mid-animation (margin bar + counterfactual $)
- [ ] `Verify chain` click captured with the `✓ CHAIN OK` result
- [ ] Offline-safe: no external fonts/assets; page renders with API down (stub state)
- [ ] Backup tab open before slot starts (fallback line rehearsed once)

## Trap questions + answers (pre-loaded, 20s each)

1. **"Doesn't the LLM decide the verdict?"**
   No. Guards, hashes, and calibrated votes decide; the LLM writes one summary
   sentence at most. Unplug the LLM and every verdict stays identical —
   rerank margin, policy hit, and test result don't come from it.

2. **"What happens when a model is cold / errors mid-demo?"**
   Fail closed. The readiness badge flips to PROVISIONING, Scan locks, and the
   Retry-After state shows the backoff. A malformed guard vote is a BLOCK,
   never a silent ALLOW. The backup tab covers a dead venue network.

3. **"Where do the cost numbers come from — did you make them up?"**
   From response headers plus the per-decision ledger (`decision_id, tokens, $, model`).
   Every table row carries its cost, the WORM chain pins it, and `make verify`
   replays the same totals. Copy the evidence bundle and check. The
   counterfactual ($0.018 frontier-only vs $0.0004 gated) is computed, not claimed.

4. **"Why not just use [chatbot gate / linter / autopilot agent]?"**
   Each gets one thing right and the demo shows where it stops: the chatbot
   can't prove, the linter can't see business logic, the autopilot can't show
   receipts. BatonGate is the handoff check after all three — cheap enough to
   run on every PR, strict enough to block, and it finishes with proof.

5. **"Did that FastAPI PR actually return 200 on an empty token?"**
   We do NOT claim that. What we verified: Discussion #15192 documents the flaw
   in the sibling helpers, #15220 fixed them with an `or not param` guard, and
   the new #11560 class lacks that guard — the veto is on the missing guard in
   code we fetched, reproducible via `scripts/repro_empty_bearer.py`. If a judge
   asks, run the harness live: it says exactly what was checked and what wasn't.
