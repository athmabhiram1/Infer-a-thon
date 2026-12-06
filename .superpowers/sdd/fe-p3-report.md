# P3 report: /how-it-works, /verify, /run-locally, /sre, 404, error, ApiOffline

Files: `web/app/{how-it-works,verify,run-locally,sre}/page.tsx`, `web/app/{not-found,error}.tsx`, `web/components/{how,verify,run-locally,sre,states}/*`.

- `/verify` uses the foundation's `lib/verify.ts` (git blob identical to `lane/backend-live`).
- `/sre` sample YAML is inlined verbatim (LF-normalised) from `fixtures/webhooks/validating-deleted.yaml`, `fixtures/inventory/services.yaml`, `fixtures/inventory/endpointslices.yaml`, labelled synthetic. Live `/sre/check` returned RED, missing_backend yes.
- Approval ring runs from `expires_in_seconds` (API gives only a ttl, so expiry = receipt time + ttl). States idle/running/expired/consumed. Approver id and token are password inputs in React state only; token cleared after re-gate.
- Approve/re-gate verified only through Playwright `page.route` mocks (503/403/409/200, headers X-Approver-ID/Token and X-Approval-Token present, no storage/URL leak, expiry reached). Not run against the live backend.
- 503 message names BATONGATE_APPROVER_ID, BATONGATE_APPROVER_TOKEN and BATONGATE_BUILDER_ID (backend also needs the builder id).
- `ApiOffline` (`components/states/ApiOffline.tsx`, exported `ApiOffline`, `START_API_COMMAND`) is not mounted by any page yet; not screenshotted.
- `error.tsx` not triggered in a browser.
- `FAIL_CLOSED_RULES` lives in a "use client" module, so `components/how/Matrix.tsx` is a client component that reads it.
- Shared-file side effect: `next dev` with NEXT_DIST_DIR rewrote `web/tsconfig.json` includes. Not committed.
- Screenshots in `web/.shots/p3on-*`, `p3off-*` (1440/768/390), script `web/.shots/p3.mjs` (git-ignored).
