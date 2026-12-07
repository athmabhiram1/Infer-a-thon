# BatonGate web

Next.js 16 (App Router), React 19, Tailwind CSS 4. Design and rules: `../docs/FRONTEND-SPEC.md`.

## Run

```powershell
cd web
npm install
npm run dev          # http://localhost:3000
# or
npm run build; npm run start
```

The browser only calls same-origin `/api/gate/*`. `next.config.ts` rewrites that to the API.

| Variable | Where | Default | Purpose |
|---|---|---|---|
| `BATONGATE_API_URL` | server only (read when `next dev` / `next build` starts) | `http://localhost:8000` | Target of the `/api/gate/*` rewrite |

`next start` bakes rewrites at build time, so set `BATONGATE_API_URL` before `npm run build`.
The server-rendered `/decision/[id]` page also reads it at runtime, so set it for `npm run start` too (otherwise it falls back to `http://localhost:8000`, which is wrong if your API runs on another port, and shows the API as offline).
No secrets belong in the web app.

## Checks

```powershell
npx tsc --noEmit
npm run build
node scripts/shots.mjs http://localhost:3000 run "/,/_kit"   # screenshots in .shots/ (git-ignored)
```

`/_kit` is a hidden, unlinked, `noindex` page that renders every shared component in every state (synthetic data).
