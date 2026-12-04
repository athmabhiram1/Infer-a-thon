# CONTEXT7 gate log — web/app lane

BUILD_RULES §1 requires a Context7 lookup before writing framework code.
No Context7 MCP server is connected in this environment, so the two mandated
queries were run as direct doc fetches (same sources, same questions) and the
results pasted below. If Context7 and memory ever disagree, Context7 wins.

## Query 1 — shadcn/ui on Next.js

- Intended: `resolve-library-id {query: "shadcn ui Next.js", libraryName: "shadcn"}` → `/websites/ui_shadcn`
- Actual: `GET https://ui.shadcn.com/docs/installation/next` (2026-12-04)
- Question: "shadcn init for a Next.js App Router + Tailwind project; how are components added/imported?"
- Answer (doc):
  - Scaffold: `pnpm dlx shadcn@latest init -t next` (or with a visual preset via shadcn/create).
  - Add components: `pnpm dlx shadcn@latest add card` / `add button`.
  - Import from `@/components/ui/<name>`, e.g. `import { Button } from "@/components/ui/button"`,
    `import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"`.
  - Needs Tailwind + App Router + `@/*` alias (create-next-app recommended defaults).
  - Verified patterns copied: `button` (cva variants + Slot), `card` (Card/Header/Title/Description/Content/Footer),
    `table`, `badge`, `textarea` — vendored by hand into `components/ui/` in the same API shape
    (Radix Slot intentionally omitted to keep the offline build dependency-free; class API is identical).

## Query 2 — Next.js App Router project structure

- Intended: Next.js App Router docs (`resolve-library-id` → query-docs "App Router route groups / page / layout")
- Actual: `GET https://nextjs.org/docs/app/getting-started/project-structure` (2026-12-04)
- Question: "How do route groups, page/layout files, and the (app) convention work?"
- Answer (doc):
  - Folders define URL segments; a route is public when a `page` (`page.tsx`) exists.
  - `layout.tsx` wraps children; root `app/layout.tsx` must render `<html>` + `<body>`.
  - Route groups `(name)` organize code without affecting the URL: `app/(app)/cockpit/page.tsx` → `/cockpit`.
  - `loading`/`error`/`not-found`/`route` are the other special files; `_folder` opts out of routing.
  - Verified patterns copied: `app/layout.tsx` (root layout) + `app/(app)/cockpit/page.tsx` and
    `app/(app)/verify/page.tsx` (group `(app)` keeps the visible URLs exactly `/cockpit` and `/verify`).

## Decision

Both sources agreed with prior knowledge, so no correction was needed. Components follow the
shadcn API shape; routing follows the App Router group convention above.
