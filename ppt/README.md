# ppt/ — BatonGate hackathon deck screenshots

Verified demo captures of the landing page (`/`) and cockpit (`/cockpit`) for the BatonGate hackathon deck. All 13 PNGs were opened and confirmed to render (no blanks or skeletons).

| File | Size (WxH, KB) | Deck slide | What it shows |
| --- | --- | --- | --- |
| [01-landing-hero-1440.png](01-landing-hero-1440.png) | 1440x900, 343.2 KB | Slide 1 (title) | Landing hero: nav bar with BatonGate/Overview/Cockpit links and "API ready · warmed in 2,047 ms". Headline "A pull-request gate that shows its work." with "Open the cockpit" / "See how a verdict is made" buttons. Red "RED / FAIL-CLOSED" stamp (marked illustrative) and a 6-station SIE pipeline strip at the bottom. |
| [02-cockpit-full-1440.png](02-cockpit-full-1440.png) | 1440x2573, 624.2 KB | Appendix only | Full-page desktop cockpit scroll: SCAN / GITHUB PR LINK / PASTE DIFF tabs, synthetic unified diff (37 lines), RESULT card with YELLOW verdict, WHY reasons, TESTS_TO_RUN, SERVED_BY / COST_USD / LATENCY_MS rows, SIE-models panel, SIX STATIONS strip, 10-row RECENT DECISIONS table, footer. Too tall for a slide. |
| [03-zone-command-deck.png](03-zone-command-deck.png) | 1440x900, 499.3 KB | Slide 3 | Three-column cockpit command deck: left unified-diff pane with "Load sample", center RESULT card with YELLOW badge and `ev_1805d35e7910`, right "SIE MODELS IN PATH" panel (all `loaded`) plus "ADVISORY, NEVER DECIDES" panel. |
| [04-zone-brief.png](04-zone-brief.png) | 1440x900, 431.5 KB | Slide 4 | Cockpit brief header: "CONSOLE / Cockpit" title and subtitle, "API ready, warmed in 2,047 ms" chip row with six model names, SCAN / GITHUB PR LINK / PASTE DIFF tabs, top of the synthetic diff and the YELLOW RESULT card with evidence ID. |
| [05-zone-gate-verdict.png](05-zone-gate-verdict.png) | 1440x900, 512.0 KB | Slide 5 | Real YELLOW gate verdict close-up: YELLOW badge, `EVIDENCE_ID ev_1805d35e7910` with Copy / Open receipt, WHY list (`pii_redacted`, `source_with_tests`, `rerank_margin_low`, quarantine + remediation notes), TESTS_TO_RUN, SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS, and the "advisory: not merge ready / confidence 0.12" narration. |
| [06-zone-evidence-audit.png](06-zone-evidence-audit.png) | 1440x900, 462.9 KB | Slides 6/7 | Evidence-audit mid-section: diff lines for `greeting.py` / `test_greeting.py`, WHY reason list, TESTS_TO_RUN paths, SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS `6,163 ms`, NARRATION paragraph, REMEDIATION PROPOSAL `unavailable` with disabled "Re-check with proposal" note. |
| [07-zone-decision-loop.png](07-zone-decision-loop.png) | 1440x900, 337.9 KB | Slide 7 | Decision loop: SIX STATIONS strip (Deterministic veto → PII extract → Safety guard → Leak scan → Route and rerank → Policy decides) and the 10-row RECENT DECISIONS table (YELLOW/RED/GREEN verdicts, evidence IDs, first reason, `local` served-by, `–` cost, latency ms; footer `count 10, p95 latency 14,728 ms`). |
| [08-cost-strip.png](08-cost-strip.png) | 514x93, 22.5 KB | Slide 8 | Tight crop of the result economics rows: SERVED_BY `local`, COST_USD `not metered`, LATENCY_MS `6,163 ms`. Supports the local-first economics point. |
| [m1-landing-390.png](m1-landing-390.png) | 390x844, 216.6 KB | Alt title visual | Mobile landing hero (390 wide): stacked headline "A pull-request gate that shows its work.", explainer sentence, "Open the cockpit" / "See how a verdict is made" buttons, paste-PR hint. |
| [m2-cockpit-top-390.png](m2-cockpit-top-390.png) | 390x844, 236.7 KB | Slide 9 | Mobile cockpit top: CONSOLE/Cockpit header, "API ready" line with model chips, SCAN / GITHUB PR LINK / PASTE DIFF tabs, public-PR URL field with "Fetch PR" button and "REAL PRS TO TRY" fastapi links. |
| [m3-cockpit-gate-390.png](m3-cockpit-gate-390.png) | 390x844, 224.4 KB | Do-not-use (empty state) | Mobile EMPTY state: RESULT "No run yet" explainer card plus "SIE MODELS IN PATH" loaded list. Superseded by `05-zone-gate-verdict.png`; do not put on a slide. |
| [m4-cockpit-full-390.png](m4-cockpit-full-390.png) | 390x3794, 367.1 KB | Appendix only | Full-page mobile cockpit scroll: scan card, "No run yet" result, models panel, six stations, recent-decisions table, footer. Too tall for a slide. |
| [sweep-cockpit-gate-red-503.png](sweep-cockpit-gate-red-503.png) | 1535x674, 534.9 KB | Do-not-use (pre-fix evidence) | Pre-fix 503 sweep evidence: cockpit mid-scroll with Budget/Run-gate row, six stations, and a RED `ev_44830a61affa` recent-decisions table. Kept as debugging evidence only; do not put on a slide. |

## Thumbnails

<img src="01-landing-hero-1440.png" width="600" alt="landing hero">
<img src="03-zone-command-deck.png" width="600" alt="command deck">
<img src="04-zone-brief.png" width="600" alt="cockpit brief">
<img src="05-zone-gate-verdict.png" width="600" alt="yellow gate verdict">
<img src="06-zone-evidence-audit.png" width="600" alt="evidence audit">
<img src="07-zone-decision-loop.png" width="600" alt="decision loop">
<img src="08-cost-strip.png" width="400" alt="cost strip">
<img src="m1-landing-390.png" width="220" alt="mobile landing">
<img src="m2-cockpit-top-390.png" width="220" alt="mobile cockpit top">
<img src="m3-cockpit-gate-390.png" width="220" alt="mobile empty state, do not use">
<img src="02-cockpit-full-1440.png" width="300" alt="full desktop cockpit, appendix only">
<img src="m4-cockpit-full-390.png" width="180" alt="full mobile cockpit, appendix only">
<img src="sweep-cockpit-gate-red-503.png" width="600" alt="pre-fix 503 evidence, do not use">

## How to use

- Slide 1 (title): `01-landing-hero-1440.png` (alt: `m1-landing-390.png` if a mobile visual fits better).
- Slide 3: `03-zone-command-deck.png` — the three-pane command deck.
- Slide 4: `04-zone-brief.png` — what the cockpit asks for.
- Slide 5: `05-zone-gate-verdict.png` — the real YELLOW verdict (`ev_1805d35e7910`).
- Slides 6/7: `06-zone-evidence-audit.png` — receipt/audit detail.
- Slide 7: `07-zone-decision-loop.png` — six stations + recent-decisions loop.
- Slide 8: `08-cost-strip.png` — COST_USD "not metered" local-first economics.
- Slide 9: `m2-cockpit-top-390.png` — mobile / responsive proof.
- Appendix only: `02-cockpit-full-1440.png` and `m4-cockpit-full-390.png` (full-page captures, too tall for slides; show scaled or cropped).
- Do-not-use: `m3-cockpit-gate-390.png` (empty state, superseded by 05) and `sweep-cockpit-gate-red-503.png` (pre-fix 503 evidence).
- Regeneration: if the UI changes, re-capture from `/` (hero, 1440x900 and 390x844) and `/cockpit` (command deck, brief, verdict, audit, decision-loop zones, cost strip, mobile top) and update the Size column with exact byte counts.
