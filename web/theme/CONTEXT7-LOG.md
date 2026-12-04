# Context7 verification log — landing lane (lane/web-landing)

Owner: landing lane. Scope: ONLY `web/theme/*`, `web/app/(landing)/**`,
`web/components/landing/**`.

## Environment note (2026-12-04)

The Context7 MCP tool (`/websites/ui_sh …`) referenced in the lane brief is
**not available in this execution environment** — no MCP tool surface is
exposed here, and no `search`/`execute` catalog entry provides it. The
available network tools are plain web fetch/search plus the local shell.

## Decision: zero external component imports

Because verification was impossible, the landing uses **zero shadcn/ui,
Magic UI, and Aceternity imports** — every landing component is a
self-contained React Server Component styled by owned CSS
(`web/theme/tokens.css` + `web/components/landing/landing.css`), with no
third-party component dependency at all. Vacuously, there is no unverified
shadcn import to log.

Patterns that would normally come from those libraries were re-implemented
in owned code with plain platform primitives:

| Intended pattern      | Owned replacement (no library)                          |
| --------------------- | ------------------------------------------------------- |
| shadcn `button`       | `.btn` / `.btn-primary` / `.btn-ghost` in tokens.css     |
| shadcn `card`         | `.card` in tokens.css                                   |
| shadcn `badge`        | `.pill` / `.pill-ship|fix|block` in tokens.css           |
| shadcn `accordion`    | Native `<details>`/`<summary>` in `Faq.tsx` (no JS)     |
| Magic/Aceternity hero | Single `sie-rise` keyframe + staggered `--d` delays     |

No animation was invented beyond one standard fade-rise load reveal and
plain hover transitions, per the "FREE patterns only, never invent"
constraint. No keyframes from paid 21st.dev kits are used.

## Queries that WOULD have been run (for the record)

Had Context7 been reachable, the following lookups would have preceded any
import (none were needed, so none were run):

1. `shadcn accordion` — to confirm `components/ui/accordion.tsx` export
   shape before any FAQ accordion import. NOT USED (native `<details>`).
2. `shadcn button` / `shadcn badge` / `shadcn card` — to confirm variant
   prop names before styling CTAs/pills/cards. NOT USED (owned CSS).
3. `magicui …` / `aceternity …` — any hero/marquee effect before use.
   NOT USED.

## Instruction to fixer / future lanes

If any lane later adds a real `shadcn/ui` (or Magic UI / Aceternity)
import to the landing, re-verify that exact import via Context7 FIRST and
append the query + result below before committing. Do not import from
`web/components/ui/**` — that tree is fixer-owned.
