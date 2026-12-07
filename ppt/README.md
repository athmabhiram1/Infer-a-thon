# ppt/ — BatonGate hackathon deck screenshots

Verified demo captures of the landing page (`/`) and cockpit (`/cockpit`). All 13 PNGs were opened and confirmed to render (no blanks or skeletons). The [main README](../README.md#deck-assets) carries the slide table of contents; this file shows every shot with its notes.

## Slide shots (use these in the deck)

### 01-landing-hero-1440.png — Slide 1 (title) · 1440x900, 343.2 KB

<img src="01-landing-hero-1440.png" width="600" alt="landing hero">

Landing hero: nav bar with BatonGate/Overview/Cockpit links and "API ready · warmed in 2,047 ms". Headline "A pull-request gate that shows its work." with "Open the cockpit" / "See how a verdict is made" buttons. 6-station SIE pipeline strip at the bottom.

### 03-zone-command-deck.png — Slide 3 · 1440x900, 499.3 KB

<img src="03-zone-command-deck.png" width="600" alt="command deck">

Three-column cockpit command deck: left unified-diff pane with "Load sample", center RESULT card with YELLOW badge and `ev_1805d35e7910`, right "SIE MODELS IN PATH" panel (all `loaded`) plus "ADVISORY, NEVER DECIDES" panel.

### 04-zone-brief.png — Slide 4 · 1440x900, 431.5 KB

<img src="04-zone-brief.png" width="600" alt="cockpit brief">

Cockpit brief header: "CONSOLE / Cockpit" title and subtitle, "API ready, warmed in 2,047 ms" chip row with six model names, SCAN / GITHUB PR LINK / PASTE DIFF tabs, top of the synthetic diff and the YELLOW RESULT card with evidence ID.

### 05-zone-gate-verdict.png — Slide 5 · 1440x900, 512.0 KB

<img src="05-zone-gate-verdict.png" width="600" alt="yellow gate verdict">

Real YELLOW gate verdict close-up: YELLOW badge, `EVIDENCE_ID ev_1805d35e7910` with Copy / Open receipt, WHY list (`pii_redacted`, `source_with_tests`, `rerank_margin_low`, quarantine + remediation notes), TESTS_TO_RUN, SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS, and the "advisory: not merge ready / confidence 0.12" narration.

### 06-zone-evidence-audit.png — Slides 6/7 · 1440x900, 462.9 KB

<img src="06-zone-evidence-audit.png" width="600" alt="evidence audit">

Evidence-audit mid-section: diff lines for `greeting.py` / `test_greeting.py`, WHY reason list, TESTS_TO_RUN paths, SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS `6,163 ms`, NARRATION paragraph, REMEDIATION PROPOSAL `unavailable` with disabled "Re-check with proposal" note.

### 07-zone-decision-loop.png — Slide 7 · 1440x900, 337.9 KB

<img src="07-zone-decision-loop.png" width="600" alt="decision loop">

Decision loop: SIX STATIONS strip (Deterministic veto → PII extract → Safety guard → Leak scan → Route and rerank → Policy decides) and the 10-row RECENT DECISIONS table (YELLOW/RED/GREEN verdicts, evidence IDs, first reason, `local` served-by, `–` cost, latency ms; footer `count 10, p95 latency 14,728 ms`).

### 08-cost-strip.png — Slide 8 · 514x93, 22.5 KB

<img src="08-cost-strip.png" width="400" alt="cost strip">

Tight crop of the result economics rows: SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS `6,163 ms`. Supports the local-first economics point (no per-verdict API bill).

### m1-landing-390.png — Alt title visual · 390x844, 216.6 KB

<img src="m1-landing-390.png" width="220" alt="mobile landing">

Mobile landing hero (390 wide): stacked headline "A pull-request gate that shows its work.", explainer sentence, "Open the cockpit" / "See how a verdict is made" buttons, paste-PR hint. Use if a mobile visual fits slide 1 better.

### m2-cockpit-top-390.png — Slide 9 · 390x844, 236.7 KB

<img src="m2-cockpit-top-390.png" width="220" alt="mobile cockpit top">

Mobile cockpit top: CONSOLE/Cockpit header, "API ready" line with model chips, SCAN / GITHUB PR LINK / PASTE DIFF tabs, public-PR URL field with "Fetch PR" button and "REAL PRS TO TRY" fastapi links. Phone-legibility proof.

## Appendix only (too tall for slides)

### 02-cockpit-full-1440.png — 1440x2573, 624.2 KB

<img src="02-cockpit-full-1440.png" width="300" alt="full desktop cockpit, appendix only">

Full-page desktop cockpit scroll: SCAN / GITHUB PR LINK / PASTE DIFF tabs, synthetic unified diff (37 lines), RESULT card with YELLOW verdict, WHY reasons, TESTS_TO_RUN, SERVED_BY / COST_USD / LATENCY_MS rows, SIE-models panel, SIX STATIONS strip, 10-row RECENT DECISIONS table, footer.

### m4-cockpit-full-390.png — 390x3794, 367.1 KB

<img src="m4-cockpit-full-390.png" width="180" alt="full mobile cockpit, appendix only">

Full-page mobile cockpit scroll: scan card, result, models panel, six stations, recent-decisions table, footer.

## Do not use in the deck

### m3-cockpit-gate-390.png — 390x844, 224.4 KB

<img src="m3-cockpit-gate-390.png" width="220" alt="mobile empty state, do not use">

Mobile EMPTY state ("No run yet"). Superseded by `05-zone-gate-verdict.png`.

### sweep-cockpit-gate-red-503.png — 1535x674, 534.9 KB

<img src="sweep-cockpit-gate-red-503.png" width="600" alt="pre-fix 503 evidence, do not use">

Pre-fix 503 sweep evidence (ledger-permission bug, since fixed). Kept as debugging evidence only.

## Regeneration

If the UI changes, re-capture from `/` (hero, 1440x900 and 390x844) and `/cockpit` (command deck, brief, verdict, audit, decision-loop zones, cost strip, mobile top) and update the Size line under each heading with exact byte counts.
