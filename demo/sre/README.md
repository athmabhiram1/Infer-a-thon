# SRE sample (synthetic): broken to RED, fixed to GREEN

Everything here is synthetic. No cluster is contacted. The page says "Read only. Nothing is applied to a cluster." and so should you.

## The two pairs

| Case | Webhook box | Services box | EndpointSlices box | `POST /sre/check` verdict |
|---|---|---|---|---|
| **Broken** | `webhook.yaml` | `services.yaml` (empty `List`) | `endpointslices.yaml` (empty `List`) | **RED**, `service default/guard-svc has no ready EndpointSlice address` (`reason_codes: ["SERVICE_NOT_FOUND"]`), `missing_backend: yes` |
| **Fixed** | `webhook.yaml` (unchanged) | `services-fixed.yaml` | `endpointslices-fixed.yaml` | **GREEN**, no reasons, `missing_backend: no`, dry-run "No fix proposed" |

| File | Origin |
|---|---|
| `webhook.yaml` | Same shape as `fixtures/webhooks/validating-deleted.yaml` (`ValidatingWebhookConfiguration` `guard-webhook`, webhook `guard.example.test`, `failurePolicy: Fail`, backend `default/guard-svc`) but with its own synthetic CA bundle: self-signed RSA-2048, SAN exactly `guard-svc.default.svc`, valid 2016-01-01 to 2036-01-01 UTC (well outside the 30-day near-expiry window) |
| `services.yaml`, `endpointslices.yaml` | `fixtures/inventory/services.yaml`, `endpointslices.yaml`: both empty (the Service is gone). Same text the page loads with **Load synthetic sample** (`web/components/sre/sample.ts`) |
| `services-fixed.yaml` | `fixtures/inventory/services-ready.yaml`: the `guard-svc` Service restored (LF line endings) |
| `endpointslices-fixed.yaml` | `fixtures/inventory/endpointslices-ready.yaml`: one EndpointSlice for `guard-svc` with a ready address `10.0.0.8` |
| `expected-check.response.json`, `expected-check-fixed.response.json` | Real `POST /sre/check` responses (see below) |

The "fix" is restoring the backend. The webhook itself is not edited. **Both** fixed files are needed: with the Service restored but no EndpointSlice, or a ready EndpointSlice but no Service, the verdict stays RED (both checked live on 2026-12-07).

## Exact paste instructions for the SRE page (`/sre`)

Broken case:
1. Press **Load synthetic sample**. It fills all three boxes with the broken case, so the result is RED `SERVICE_NOT_FOUND`, never GREEN.
2. Press **Check webhooks**. RED, evidence id `ev_sre_7cf99aa65636caf7`, "DRY-RUN FIX . APPLIED: FALSE" with `set_failurePolicy = Ignore` and `remove_webhook_after_replacement (applied: false)`.

Fixed case, straight after the broken one (the webhook box stays as it is):
1. Click into the **Services YAML** box, `Ctrl+A`, paste the contents of `services-fixed.yaml`.
2. Click into the **EndpointSlices YAML** box, `Ctrl+A`, paste the contents of `endpointslices-fixed.yaml`.
   (Clipboard helpers, run in a terminal outside the recorded area: `powershell -File demo\04-clip.ps1 -What SreServices`, then `-What SreSlices`. Or `Get-Content -Raw demo\sre\services-fixed.yaml | Set-Clipboard`.)
3. Press **Check webhooks**. Editing any box clears the old result, so the page asks again. GREEN, evidence id `ev_sre_522381be5bc5e27a`, and under Approval: "Nothing to approve. Every webhook checked has a ready backend."

## Measured on the live stack (2026-12-07, API :8000, web :3000)

Broken, `POST /sre/check` (HTTP 200): RED, `ev_sre_7cf99aa65636caf7`.
Fixed, same endpoint (HTTP 200):
```json
{"evidence_id":"ev_sre_522381be5bc5e27a","verdict":"GREEN","findings":[{"webhook":"guard.example.test","missing_backend":false,"failure_policy":"Fail","cert_ok":true,"blast_radius_rules":[],"excluded":false,"verdict":"GREEN","reasons":[],"reason_codes":[],"parse_error":null}],"dry_run":{"applied":false,"actions":[]}}
```
The evidence id is a digest of the input text. The fixed files have LF line endings and the browser textarea keeps LF, so the page shows the id above. If you paste CRLF text you get a different id (`ev_sre_f2dae9336facecd8` for the CRLF copy). Read the id off your screen.

Page timings in a Playwright dry-run: Check webhooks 0.2 to 0.4 s, fixed re-check 0.1 s. No SIE call is involved: the SRE verdict is deterministic Python on the pasted YAML.

## Approval (the second person) and what the re-gate really does

Approval is enabled only when three values are in `.env`. Choose any values; the builder and approver ids must differ (same id is refused with 403):
```
BATONGATE_BUILDER_ID=<any id, for example your-builder>
BATONGATE_APPROVER_ID=<a different id>
BATONGATE_APPROVER_TOKEN=<any long random string you choose>
```
Then `docker compose up -d` from the repo root (this recreates the API container with the new variables) and run the prewarm again (`demo\01-start.ps1` does this). The page's "Approval disabled" message (HTTP 503) means these are not set in the container.

On the page, under **Approval**: type the approver id and token into the two password boxes (they show dots; the page keeps them in memory only), press **Approve (single use)**, the ring counts down 120 s, then press **Re-gate**.

What the re-gate means, honestly:
- The approval token is bound to the digest of the exact input that was checked. Re-gate re-checks **that same input**, so it returns **the same verdict** (RED stays RED, same evidence id). It proves the approval was issued to a second identity, was single use and was bound to this evidence. It does **not** prove the webhook got fixed.
- After Re-gate the page shows "Approval consumed. A new approval is needed for another re-gate." and both buttons are disabled. A reused token answers HTTP 403 "approval token already used" (visible only through the API). An unused approval expires after 120 s: the page shows EXPIRED and a **Reset** button.
- Fixing is the separate step: paste the fixed manifests (above), **Check webhooks**, GREEN. Do not re-gate the fixed payload with the old approval: the token binds to the old input and `/sre/re-gate` returns 403 `approval token binding does not match request`. The sequence is RED, approve, re-gate the same input (still RED), apply the fix, fresh check (GREEN).
- The grant is written to the hash-chained ledger as `approval.granted` with the approver id (never the token), and the re-gate entry carries the approver id (`src/sre/api.py`, `tests/test_sre_approval_audit.py`). Denials are ledger entries too.

Never open `.env` on camera. The token is a local throwaway; it must not appear in any file in `demo/`.
