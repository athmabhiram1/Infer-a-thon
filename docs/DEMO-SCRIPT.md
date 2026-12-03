# DEMO SCRIPT — 90 seconds, BatonGate (Track 2)

Cockpit: `ui/cockpit.html` served by the API (or opened against a stub
`/v1/_debug/recent` JSON). Keep the URL bar visible the whole time.
One rule for the room: **the LLM only narrates — it never decides the verdict.**

> **Presenter's first line:** "Every merge is a handoff. BatonGate checks the baton before it passes."

## Beats (15s each)

| Time | What's on screen | Presenter says | Slop-killer line |
|---|---|---|---|
| 0:00–0:15 READY | Zone A: green **LOADED 92/100** badge, model digests, Retry-After "—". Scan enabled. | "Every merge is a handoff. BatonGate checks the baton before it passes. Gate is warm. Models loaded, no cold 503 on the demo path — Scan only unlocks when ready." | "BatonGate waits when it says PROVISIONING. We never cold-call on camera." |
| 0:15–0:30 GREEN | Scan `currency_symbol` rename, 12 lines → table row **SHIP ✓**, 2 display-only callers, tests `test_format.py`. | "Twelve lines, tiny rename. Two callers, display-only — SHIP. Line count said big; the call graph said safe." | "BatonGate: same diff, same answer, every run — deterministic, not vibes." |
| 0:30–0:45 RED | Scan 1-line `verify_otp() returns True` in `auth.py` → **BLOCK ⛔**, callers login→checkout→pay, secret shows `[REDACTED]`. Flip rerank **OFF→ON** (Zone B): margin 0.04→0.31, $0.0180→$0.0004. | "One line. Kills auth. Blocked — and rerank is what caught it: margin jumps, cost drops 45×." | "One line beat twelve lines. BatonGate's graph knew; line count didn't." |
| 0:45–1:00 CALIB | Zone C: calibration curve PNG + lock-sha caption. | "Thresholds aren't tuned on stage — locked in `rules.yaml`, hash-pinned before we ran. Curve says where the cut lives." | "Change a BatonGate threshold and the lock-sha changes. That's a product change, versioned." |
| 1:00–1:15 WORM | Zone D: last-3-hash ticker → press **Verify chain** → `✓ CHAIN OK`. | "Every decision lands in an append-only ledger. Verify it live — same hashes `make verify` prints." | "No hash, no claim. BatonGate replays it — verify it yourself." |
| 1:15–1:30 PROOF | Zone E: evidence card (eval_id, leak, guard score, cost, diff sha) → **Copy bundle**. Close line ↓ | "Eval id, leak status, guard score, cost, diff sha — copy the bundle, it matches the ledger." | *"Line count said PR-1 big, PR-2 tiny. BatonGate got it right — and fixed what it couldn't verify. Same diff, same answer, every run."* |

> YELLOW→GREEN beat (extended cut): `cart_total()` missing coverage → HOLD → remediation
> agent drafts a test in the sandbox, pytest passes, re-gate clears GREEN. If the 90s
> clock is strict, mention it in one line at 1:15 and show the re-gated row.

## Fallback line (say it, don't stall)

> "Live is warming — rolling the pre-recorded tab: *replay from 2 min ago, same job_id.* Same hashes, same verdicts."

Keep a second tab open with the recording before you start. Switch, don't debug.

## Recording checklist

- [ ] URL bar visible in every shot (proves real app, not slides)
- [ ] One full pass in a narrow/mobile viewport — zones stack A→verdict→B→C→D→E
- [ ] No raw secrets on screen — leaks render as `[REDACTED]` (check the RED row)
- [ ] 1 BLOCK + 1 SHIP row visible on camera at the same time
- [ ] Toggle flip captured mid-animation (margin bar + counterfactual $)
- [ ] `Verify chain` click captured with the `✓ CHAIN OK` result
- [ ] Offline-safe: no external fonts/assets; page renders with API down (stub state)

## Trap questions + answers (pre-loaded, 20s each)

1. **"Doesn't the LLM decide the verdict?"**
   No. Guards, hashes, and calibrated votes decide; the LLM writes one summary
   sentence at most. Unplug the LLM and every verdict stays identical.

2. **"What happens when a model is cold / errors mid-demo?"**
   Fail closed. The readiness badge flips to PROVISIONING, Scan locks, and the
   Retry-After state shows the backoff. A malformed guard vote is a BLOCK,
   never a silent ALLOW.

3. **"Where do the cost numbers come from — did you make them up?"**
   From response headers plus the per-decision ledger (`decision_id, tokens, $, model`).
   Every table row carries its cost, the WORM chain pins it, and `make verify`
   replays the same totals. Copy the evidence bundle and check.
