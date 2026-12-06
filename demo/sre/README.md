# SRE sample (synthetic)

| File | Copied from | Content |
|---|---|---|
| `webhook.yaml` | `fixtures/webhooks/validating-deleted.yaml` | `ValidatingWebhookConfiguration` `guard-webhook`, webhook `guard.example.test`, `failurePolicy: Fail`, backend service `default/guard-svc`, valid test CA bundle |
| `services.yaml` | `fixtures/inventory/services.yaml` | empty `List` (the `guard-svc` Service is gone) |
| `endpointslices.yaml` | `fixtures/inventory/endpointslices.yaml` | empty `List` |

These are the same three texts the SRE page puts into its boxes when you press **Load synthetic sample** (`web/components/sre/sample.ts` copies them verbatim). All of it is synthetic. No cluster is contacted; the page says "Not a real cluster", and so should you.

## Expected result (verified by a real `POST /sre/check` on 2026-12-06T11:53:08Z, HTTP 200)

**RED**, evidence id `ev_sre_2c990e0923f10684` (this id is from the kit run; the page will show its own id for your check).

```json
{"verdict":"RED",
 "findings":[{"webhook":"guard.example.test","missing_backend":true,"failure_policy":"Fail","cert_ok":true,
              "blast_radius_rules":["policy-guard -> svc/guard-svc MISSING"],"excluded":false,"verdict":"RED",
              "reasons":["service default/guard-svc has no ready EndpointSlice address"],"parse_error":null}],
 "dry_run":{"applied":false,"actions":[{"action":"set_failurePolicy","value":"Ignore"},
                                       {"action":"remove_webhook_after_replacement","applied":false}]}}
```

Full response: `expected-check.response.json`.

Say: a webhook with `failurePolicy: Fail` whose Service no longer exists blocks every pod create. The dry-run suggests two fixes and **applies nothing** (`applied:false`).

## Approval (second step) needs two people configured in `.env`

On this machine `POST /sre/approve` answers **HTTP 503** (approver not configured), so the page shows "Approval disabled". Either skip the approve beat, or enable it:

```
BATONGATE_BUILDER_ID=demo-builder
BATONGATE_APPROVER_ID=demo-reviewer
BATONGATE_APPROVER_TOKEN=<pick a long random string yourself>
```

The three values are placeholders, you choose them. Builder and approver ids must differ (same id is refused with 403). Then recreate the container from the project directory: `docker compose up -d api` (use the same `BATONGATE_API_PORT`), run `python scripts/prewarm.py` again (new startup id), and type the reviewer id and token into the two password boxes on the SRE page. Never open `.env` on camera. The approval token is single use and lives 120 seconds. After **Approve** the page re-gates; that re-gate path was **not** exercised in this session, so dry-run it yourself before promising it.
