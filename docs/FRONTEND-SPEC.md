# BatonGate frontend build spec ("Press Room" theme)

Source of truth for building `web/` (Next.js). Derived from the Stitch v4 design and corrected against the real backend.
The Stitch HTML is a visual reference only; where it disagrees with this document, this document wins.
Reference exports on the user's machine (read-only, untracked, never commit or copy into the repo):
`c:\Users\athma\OneDrive\Desktop\my projects\​Infer-a-Thon\stitch_batongate_pr_assurance_platform\stitch_batongate_pr_assurance_platform\<screen>\code.html`
(zero-width space before "Infer-a-Thon" in the path). That folder holds the v3 export; v4 changes are specified below.

## 1. Stack and rules

- Next.js 16.5.0 (App Router), React 19.3.1, TypeScript, Tailwind CSS 4.3.5 with `@tailwindcss/postcss`, `clsx`, `tailwind-merge`.
  No other UI libs, no icon packs, no animation libs (CSS + small hooks only). Fonts via `next/font/google`: Gelasio (display, 600/700 + 700 italic), Lato (400/700), Red Hat Mono (400/500).
- One token file: `app/globals.css` (`@import "tailwindcss"; @theme { ... }`). No hex in `.tsx`. No CDN, no inline Tailwind config, no `theme/` folder, single `next.config.ts`, single `postcss.config.mjs`.
- Light "Press Room" theme is default; "Night Press" is the dark variant via `[data-theme="night"]` on `<html>` with a toggle in the shell (persist in localStorage, default light; do not follow OS).
- Everything respects `prefers-reduced-motion` (final states, no transitions/animations).
- Honesty rule: never render an invented verdict, id, hash, cost, latency, count, or model. Unknown = em dash + reason. Placeholders from the design (`{{x}}`) are replaced by live data or an em dash. No fake PASS/FAIL, no sample data presented as real. Decorative/illustrative visuals must be captioned "illustrative".
- Browser talks only to same-origin `/api/gate/*`, rewritten in `next.config.ts` to `${BATONGATE_API_URL ?? "http://localhost:8001"}/*`. No CORS reliance. Do not reference `SIE_BASE_URL`.
- Never put secrets in the web app. Never show env values.

## 2. Tokens (exact)

Light: `bg #F5EFE4`, `surface #EDE4D3`, `surface-2 #E2D6C0`, `line #CDBFA6`, `text #1E1A17`, `text-muted #5A5047`, `text-dim #665C50`, `accent #5B2245`, `accent-hover #431833`, `on-accent #F5EFE4`, `accent-wash #F0D9DF`, `green #4F7A3A` (on `#F7F2E8`), `yellow #D99A00` (on `#1E1A17`), `red #B3261E` (on `#F5EFE4`).
Night: `bg #171310`, `surface #211B17`, `surface-2 #2D2520`, `line #3E342D`, `text #F1E9DB`, `text-muted #C4B9A8`, `text-dim #9C9080`, `accent #D49BB8` (on `#171310`), `green #6FA355`, `yellow #F0B429`, `red #E0534A` (all on `#171310`).
Verdict colors only on verdicts, verdict marks, row left edges and the fail-closed list. Every verdict = color + word (GREEN/YELLOW/RED) + glyph (● circle, ▲ triangle, ■ square).
Radius 2px. Hairline 1px `line`. Hard offset shadow `3px 3px 0 var(--line)` on exactly one element per screen (primary action or active result stamp). Everything else is hairline only.
Paper texture: fixed SVG feTurbulence noise overlay at ~3.5% opacity on `bg` (no dot grid). Selection color = accent-wash.
Type scale (px): display-xl clamp(56, 6.2vw, 96)/1.04 -0.025em Gelasio 700; display-lg 40/46; headline-md 24/30; body-lg 17/26; body-md 14/21; label-sm 12 caps 0.12em Lato 700; mono-md 13/20, mono-sm 12/16 Red Hat Mono with tabular-nums. Max content width 1360px, page padding 32px (16px mobile).

## 3. Shell (every page)

- Top bar, 64px: square mark + "BatonGate" (Gelasio). Two-tier nav separated by a 1px vertical rule: Product: Overview `/`, How it works `/how-it-works`, SIE models `/models`. Console: Cockpit `/cockpit`, SRE `/sre`, Verify `/verify`, Evals `/evals`, Ledger `/ledger`. Right: outlined "Run locally" button `/run-locally`, theme toggle, and the API status chip (live from `GET /healthz`: "API offline" / "API up, models not warmed" / "API ready · warmed in N ms"). Active item has a 2px accent underline that slides between items (200ms). Below 1024px: full-screen menu sheet with the same grouping.
- Footer: "MIT licence. Built for Infer-a-Thon, Track 2. SIE gives signals. Python decides." plus all page links.
- Route transition: 180ms fade + 6px rise on `<main>`.
- Global: toast (Copied ✓ 1.2s), focus ring 2px accent offset 2px, skip link.

## 4. Shared components (build once in foundation, reuse everywhere)

- `VerdictStamp` (sizes sm/md/xl; props verdict, rotate?, animate?). Landing animation: scale 1.25 and 4deg to 1 and 0deg (xl hero uses -6deg final) in 220ms cubic-bezier(.2,.9,.3,1.1) plus one expanding ring (420ms fade). Unknown verdict renders neutral "—".
- `Baton` timeline (`BatonTimeline`): six stations, horizontal on >=1024px (ruled line, square nodes, baton square with fading accent-wash trail, squash scaleY .85 for 120ms on arrival, node fills accent), vertical on mobile. Props: `mode: "replay" | "live"`, `stations`, `activeIndex`, `states[]` (waiting/asking/passed/failed). Replay mode loops (900ms per station, 10s cycle) and is always captioned "illustrative replay". Live mode is driven by props (Cockpit). SIE stations show a 3-dot "asking SIE" pulse (120ms stagger) while active.
- Stations (fixed, real): 1 Deterministic veto (plain Python) · 2 PII extract `fastino/gliner2-large-v1` (extract) · 3 Safety guard `Qwen/Qwen3Guard-Gen-4B` (chat_completions) · 4 Leak scan `BAAI/bge-m3` (encode) · 5 Route and rerank `Qwen/Qwen3-Reranker-4B` (score) · 6 Policy decides (plain Python). Advisory (not on the verdict path, shown separately): narrate `Qwen/Qwen3.5-4B`, decide `fastino/GLiNER2.5-Decide`.
- `Receipt` (till-receipt record: dashed top/bottom tear edges, mono, dotted leaders between field name and value, fields evidence_id, verdict, why[], served_by, cost_usd, latency_ms, prev_hash, entry_hash; hashes highlight accent-wash on hover and on neighbor-hover).
- `ChainRow`, `ReceiptNeighbor` (prev/next block with 1px connector), `Table` (row left edge 4px verdict color, row reveal 8px rise 60ms stagger, selected row accent-wash, expandable row), `Chip`, `Button` (primary with hard shadow that collapses 2px on press; secondary; ghost), `CopyButton` (morphs to "Copied ✓"), `StatusDot`, `Skeleton`, `Toast`, `Reveal` (IntersectionObserver wrapper: rule draws left to right 500ms, children rise 8px; once), `CountUp` (600ms, once, only when a numeric value first arrives; em dash when null), `WordReveal` (mask reveal per word, 70ms stagger, 600ms cubic-bezier(.2,.8,.2,1)), `Section` variants (paper / ink band / surface band).
- Hooks: `useReducedMotion`, `useInView`, `usePolling(fn, ms, {pauseWhenHidden:true})`, `useApi`.

## 5. Pages

Layout rhythm rule: no two adjacent sections share a structure. Paper, ink band (Night colors regardless of theme), surface band alternate.

### `/` Overview
1. Hero, full-bleed, no card. Giant headline "A pull-request gate that **shows its work.**" ("shows its work." italic with 6px accent bar drawn under it after the word reveal). Right of lower headline (>=1024px): decorative `VerdictStamp xl` square RED -6deg ~208px labelled "FAIL-CLOSED", caption "illustrative". Paragraph: "BatonGate asks Superlinked SIE models for signals and lets deterministic code decide. If a signal is missing, it fails closed." Buttons: primary "Open the cockpit" -> `/cockpit` (the only hard-shadow element besides the stamp), secondary "See how a verdict is made" -> `/how-it-works`.
2. Under hero: `BatonTimeline mode="replay"` full width on one ruled line, no card; left caption "N SIE models on the live path" where N is computed from `/v1/models` (models with group "gate"), em dash offline; right caption "illustrative replay".
3. Live strip: one ruled mono line "Last decision {verdict} {evidence_id} {latency_ms} ms · Decisions this session {count}" from `/v1/_debug/recent`; offline: "API offline. Start it with: docker compose up -d --build api".
4. "Fails closed": ink band, left heading + sentence "Models return signals; Python enforces invariants. Any missing signal, unparsed guard output, or budget breach blocks the merge.", right: ruled list situation -> chip: No warm-up receipt ■ RED · Guard output unparsed: never GREEN · Secret in diff ■ RED and redacted · Over budget ■ RED · Unknown blast radius ▲ YELLOW at best · Ledger write fails ■ RED. Chips color-sequence in as the band enters view.
5. "Receipts": split. Left heading + sentence ("Every decision receives an evidence ID and appends to a hash-chained ledger."). Right: `ReceiptNeighbor(prev)` -> `Receipt` -> `ReceiptNeighbor(next)`. Fed by the latest decision from `/v1/decisions` when available; otherwise field names with em dashes and caption "field names only, values come from your run".
6. "Two lanes": two columns, one vertical rule. PR gate: mini line diagram "diff -> SIE signals -> Python rules -> verdict" + one sentence ("Scores unified diffs with four SIE models on the verdict path and writes a hash-chained receipt."); link Open Cockpit. SRE webhook check: "webhook YAML -> missing Service -> 120s approval -> re-gate" + one sentence; link Open SRE lane.
7. Closing band on surface: "Inspect the live path" + three text links (Cockpit, SIE models, Verify).

### `/how-it-works`
Heading, intro line, annotated six-row trace (columns: step, name, what it does, "plain Python" or `SIE: extract|chat_completions|encode|score`); SIE rows get an accent marker. Then fail-closed matrix (same data as Overview) and the "Why SIE signals and not an LLM verdict" note. Also a short "Advisory only" block listing narrate and decide as non-deciding. Use `Reveal`. Mobile: stacked list.

### `/models`
Three groups from `GET /v1/models`: "Called on every /gate request" (rerank 4B, gliner2, Qwen3Guard, bge-m3 leak scan), "Called by scripts or advisory" (Qwen3.5-4B narrate, GLiNER2.5-Decide, Qwen3-Reranker-0.6B, Qwen3.8-27B-FP8 remediation), "Configured, not yet called" (granite-guardian, gliclass). Columns: model id (mono), SIE call, purpose, code path, live status chip (loaded / not observed / unknown, from prewarm receipt), last probed. Real values come from the API (`/v1/models`); the frontend must not hardcode status.

### `/cockpit` (one coherent state at a time)
- Slim readiness line (no box): status dot, "API ready, warmed in N ms", prewarm model chips, last checked.
- Two columns: Scan (line-numbered diff editor, budget cents, "Load sample" which loads a clearly labelled synthetic sample, "Run gate" primary) and Result. Result states: idle (explains what happens), running (BatonTimeline live), done (VerdictStamp, evidence_id with CopyButton, rows why[], tests_to_run[], served_by, cost_usd ("not metered" if null), latency_ms, narration block labelled "advisory, never decides" with merge_ready/confidence when present, remediation proposal row collapsed with chevron and "Re-check with proposal" calling `POST /gate/recheck`), 503 banner (fail-closed with why[0]), offline (button disabled, command to start API), validation error.
- Right rail: SIE models in path with status marks from `/v1/models`.
- Six-station progress line under the columns showing the finished run; failed station outlined red when a reason code maps to a station.
- Recent decisions table (poll 2s): 4px verdict left edge, first/selected row accent-wash and expandable (reasons and metering JSON), footer stats count, p95 latency, total known cost. Rows link to `/decision/[id]`.
- Progress is indicative: while a request is in flight the baton advances on a timer tied to typical stage latency and snaps to the real result on response. Label it "progress is indicative" in the UI. If the API returns per-stage info (see API contract) use it.

### `/sre`
Four-step horizontal flow; left: three YAML textareas (webhook, services, endpointslices) + "Check webhooks" -> `POST /sre/check`; right: verdict, findings, dry-run fix block, approval ring (120s SVG ring countdown from the real token expiry returned by the API; states idle, running, expired, consumed), "Approve (single use)" -> `POST /sre/approve` (needs headers X-Approver-ID/X-Approver-Token: NEVER embed secrets; the UI asks the user to type approver id and token into password fields held in memory only), then `POST /sre/re-gate`. If the approver env is not configured the API returns 503: show "Approval disabled: set BATONGATE_APPROVER_ID and BATONGATE_APPROVER_TOKEN in .env". Provide a "Load synthetic sample" for the three YAML fields using the repo fixtures (see `fixtures/webhooks`, `fixtures/inventory` and `evals/sre`; read them, do not invent YAML).

### `/verify`
Drop zone + textarea, file picker, Verify button, PASS/FAIL with reasons, "what is checked". Logic: keep `lib/verify.ts` behavior from the previous web app (`git show lane/backend-live:web/lib/verify.ts`) unchanged; port it as-is. States: empty, drag-over, PASS, FAIL.

### `/evals`
From `GET /v1/evals/latest`: summary tiles (matches X/N, p50, p95, total known cost or "not metered"), 3x3 confusion matrix with real counts, labeled-cases table with filters All/Matches/Mismatches, mismatch rows accent-wash with expandable trace, header caption "Live run against SIE Serverless. {generated_utc}" (use the report's own `mode` and `generated_utc`; if mode is offline say "Offline run"). Count-up on tiles.

### `/ledger`
Heading, head-hash badge, "Verify chain" -> `GET /v1/ledger/verify` -> CHAIN VALID / CHAIN BROKEN at seq. Vertical chain of `ChainRow`s (continuous 1px line with nodes, 4px verdict edge, hash hover highlights prev link). Pagination ("Load older"). Empty state row with em dash and reason.

### `/decision/[id]`
`Receipt` full page + prev/next links, back to cockpit, Copy bundle (JSON of the record). 404 when unknown: use the 404 page.

### `/run-locally`
Tabs bash/PowerShell with a Copy all button. Steps (REAL commands only):
1. `docker compose up -d --build api`
2. `python scripts/prewarm.py` (PowerShell: `$env:BATONGATE_HEALTHZ_URL="http://localhost:8001/healthz"; python scripts/prewarm.py` when the API is on port 8001; default port is 8000)
3. Scan: open the Cockpit, or `curl -s localhost:8000/gate -H "content-type: application/json" -d '{"diff":"..."}'`
4. Verify: `python scripts/verify_chain.py ledger/audit.jsonl` and `python scripts/run_eval.py --live --url http://localhost:8000/gate`
"Check my setup" panel reads `/healthz` live: api_up, loaded (prewarm receipt), warm_ms, prewarm_models. Env table: `SIE_API_KEY` (required, set in .env, never shown), `BATONGATE_API_PORT` (optional host port), `BATONGATE_APPROVER_ID` / `BATONGATE_APPROVER_TOKEN` (optional, SRE approval), `BATONGATE_CORS_ORIGINS` (optional). No other variables.

### 404 and API offline
Full-page states as in the export, with the real command `docker compose up -d --build api`. A global offline detector shows the offline page only for fetch failures on API-critical pages (Cockpit, Ledger, Evals, Models); marketing pages degrade to em dashes.

## 6. Motion (implement for real)

headline words (WordReveal) · underline bar draw 500ms after headline · stamp landing · baton travel with squash and node fill · SIE 3-dot pulse · Reveal rules and row stagger · CountUp · nav underline slide 200ms · button press collapse 120ms · CopyButton morph 1.2s · route fade 180ms. No parallax, no cursor effects, no decorative loops except the replay timeline (captioned) and the polling status dot.

## 7. Verification (every task)

`npm run build` clean, `npx tsc --noEmit` clean, `npm run lint` clean if configured. Pages render with API offline (em dashes, no crashes) and with the API at `http://localhost:8001`. Check at 1440, 768, 390 widths with a headless browser if available (Playwright is acceptable as a dev dependency, screenshots go to `web/.shots/`, git-ignored). Reduced motion verified by emulation.
