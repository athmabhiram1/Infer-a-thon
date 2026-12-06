# Frontend foundation report

Branch `lane/frontend`, dir `web/`. Next 16.5.0, React 19.3.1, Tailwind 4.3.5 (+ `@tailwindcss/postcss`), clsx, tailwind-merge, TypeScript 5.9, Playwright (dev). No ESLint (omitted, `next lint` is gone in 16).

## Conventions
- Import alias `@/` = `web/`. Tokens only in `app/globals.css` (CSS vars, `@theme inline`). Tailwind classes: `bg-bg bg-surface bg-surface-2 border-line text-text text-text-muted text-text-dim bg-accent text-on-accent bg-accent-wash bg-green|yellow|red text-on-*`, `shadow-hard`, `font-display|sans|mono`.
- Type classes (globals.css): `t-display-xl t-display-lg t-headline t-body-lg t-body t-label t-mono t-mono-sm`. Container: `<Container>` or `.container-page`.
- Ink band = `.theme-night` subtree (Night vars regardless of theme). Night-only values not in spec (derived): accent-hover `#E4B4C9`, accent-wash `#3A2531`, on-accent `#171310`.
- `a { color: inherit }` lives in `@layer base` (unlayered would beat utilities).
- Hidden kit route folder is `app/%5Fkit` (a literal `_kit` folder is private in App Router). URL: `/_kit`.
- Reduced motion: CSS kills animation/transition globally; components also switch to final state via `useReducedMotion`.
- Files written with PowerShell `Set-Content -Encoding utf8` get a BOM and break Turbopack for tsconfig. Use no-BOM writers.

## lib exports
`lib/verdict.ts`: `Verdict`, `asVerdict(unknown)`, `VERDICT_GLYPH/FILL/TEXT/VAR`, `EM_DASH`.
`lib/stations.ts`: `STATIONS: Station[]` (id,n,name,model|null,call,sie,does), `ADVISORY`, `StationState = "waiting"|"asking"|"passed"|"failed"`.
`lib/cn.ts`: `cn(...)`.
`lib/hooks.ts` (client): `useReducedMotion(): boolean`; `useInView<T>({once?,rootMargin?,threshold?}) -> {ref, inView}`; `usePolling<T>(fn, ms, {pauseWhenHidden=true, enabled=true}) -> {data: T|null, loading, updatedAt, refresh}`; `useApi<T>(fn: () => Promise<ApiResult<T>>, deps?) -> {result: ApiResult<T>|null, loading, reload}`.
`lib/verify.ts`: unchanged copy of the old file (`CheckResult`, checks). Another agent builds `/verify`.

## lib/api.ts (never throws)
`ApiResult<T> = {ok:true,status,data} | {ok:false,status:number|null,offline:boolean,error:string,body:unknown}`. Base `/api/gate`. `offline` = network failure/timeout, or non-JSON 5xx from the proxy.
- `getHealth(): Health {status,loaded,startup_id,prewarm_roles,prewarm_models,warm_ms|null}`
- `getRecent(): RecentEntry[]` (oldest first; id, verdict, why, served_by, cost, latency, metering, summary, advisory)
- `getModels(): ModelInfo[] {id,group,role,sie_call,purpose,code_path,status:"loaded"|"not_observed"|"unknown",last_probed}`
- `getDecisions({limit?, before_seq?}): {items: DecisionRecord[], next_before_seq, head_hash}` newest first
- `getDecision(id): DecisionDetail` = DecisionRecord + `prev`/`next` `{evidence_id,seq,entry_hash}|null`; 404 => `{ok:false,status:404}`
- `DecisionRecord {seq,ts,evidence_id,verdict,why,served_by,cost_usd,latency_ms,prev_hash,entry_hash,input_sha256,raw}` (`ts` usually null)
- `getLedgerVerify(): {valid,entries,head_hash,broken_at,reason}` (broken_at from `broken_at_seq`)
- `getEvalsLatest(): EvalsLatest {mode,generated_utc,verdict_match,verdict_match_rate,n,p50_ms,p95_ms,cost:{metered_rows,unknown_rows,total_known},confusion[expected][actual],rows:EvalRow[],rows_truncated}`
- `postGate(diff, budgetCents=20): GateVerdict` (incl. `stages: GateStage[]|null` `{name,ms,status}`; `GATE_STAGE_NAMES`); `postRecheck(diff, proposalId, budgetCents)`. On 503 use `failClosedVerdict(result)` to get the fail-closed GateVerdict from `body`. `parseGateVerdict`.
- `postSreCheck({webhook_yaml,services_yaml,endpointslices_yaml}): SreCheck`; `postSreApprove(evidenceId, approved, approverId, approverToken): SreApproval {approval_token, expires_in_seconds,...}`; `postSreRegate({...yaml, evidence_id}, approvalToken, approverId, approverToken): SreRegate`.
- Helpers: `p95(values)`, `sumKnown(values)` (null when none known), `formatCost(usd, nullText="not metered")`, `formatMs`, `shortHash`.
- Contract re-check done against `backend-live/docs/API-CONTRACT.md` (models `last_probed_utc`, decisions `next_before_seq`, ledger `broken_at_seq`, evals shape, `stages`). Stage names are backend ones; BatonTimeline stations are the 6 spec stations. Mapping (guard covers stations 2+3, leak_scan is station 4, route 5, deterministic_veto 1, policy 6) is for the cockpit agent to do.

## Components
UI (`components/ui/*`):
- `Button({variant:"primary"|"secondary"|"ghost", size:"sm"|"md", flat?, ...button props})`, `ButtonLink({href, ...same})` (external http(s) => `<a>`), `buttonClasses(...)`. Primary has the hard shadow; pass `flat` for any second primary on a screen.
- `Chip({tone:"neutral"|"accent"|"outline"|Verdict, mono?, className, style, title})`, `VerdictChip({verdict|null, className, style})`.
- `StatusDot({state:"ready"|"warming"|"offline"|"unknown", pulse?})`, `Skeleton({className})`.
- `CopyButton({value: string|(()=>string), label="Copy", variant="ghost", size="sm", ariaLabel})` morphs to "Copied ✓" 1.2s + toast.
- `ToastProvider` (in layout), `useToast(): (msg, ms=1200) => void`.
- `Table`: `TableWrap, Table, THead, TBody, TH, TD({mono?}), TR({verdict?, selected?, index? (60ms stagger), onClick?, expanded?}), TRExpand({open, colSpan})`.
- `Reveal({as?, rule?, rise=true, delay=0})`, `CountUp({value:number|null, duration=600, decimals, prefix, suffix})`, `WordReveal({text, as?, startIndex?, stagger=70})` (server-safe, CSS only).
- `Section({variant:"paper"|"ink"|"surface", id?, className, innerClassName, labelledBy})`, `Container`, `Eyebrow`, `PageStub`.
- `VerdictStamp({verdict|null, size:"sm"|"md"|"xl", rotate?, animate=true, shadow=false, label?})` (re-key on verdict change to replay landing).
Baton: `BatonTimeline({mode:"replay"|"live", stations?, activeIndex?, states?: StationState[], caption?, compact?})`. Replay always shows "illustrative replay" and loops only while visible.
Receipt: `Receipt({data?: ReceiptData|null, note?, hoverHash?, onHoverHash?})`, `ReceiptNeighbor({direction, evidenceId?, verdict?, hash?, href?, emptyText?, hoverHash?, onHoverHash?})`, `ReceiptChain({prev?, current?, next?, nextPendingText?, prevEmptyText?, note?, linkBase="/decision"})` (owns hover state; takes `DecisionRecord`s), `ChainRow({row, href?, first?, last?, index?, hoverHash?, onHoverHash?})` inside an `<ol>`; share one hover state across rows. `HashText`.
Shell: `SiteHeader`, `MobileMenu`, `SiteFooter`, `RouteTransition`, `ThemeToggle`, `ApiStatusChip`, `HealthProvider` + `useHealth(): {result, phase:"checking"|"offline"|"up"|"ready", health, updatedAt, refresh}` + `healthLabel`. All wired in `app/layout.tsx`.

## Pages
Built: `/` (components in `components/overview/*`; `FAIL_CLOSED_RULES` exported from `FailClosed.tsx` for /how-it-works). `/_kit` dev kit.
Stubs (`PageStub`): `/how-it-works /models /cockpit /sre /verify /evals /ledger /run-locally /decision/[id]` (async params). `not-found.tsx`, `error.tsx` simple.

## Verification
`npx tsc --noEmit` clean; `npm run build` clean (12 routes). Playwright via `web/scripts/shots.mjs` against `next start` (API at 8001) and `next dev` with `BATONGATE_API_URL=http://localhost:9` (offline), widths 1440/768/390, Night + reduced-motion runs of `/`. Fixed during QA: link color overridden by unlayered `a{}`, stamp glyph overlapping word, receipt leader on tall rows.
