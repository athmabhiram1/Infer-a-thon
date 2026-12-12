# SIE narrate + decide: verified contracts

Both calls are advisory. Neither returns a verdict; deterministic code decides.

## Narrate: `Qwen/Qwen3.5-4B` via `chat_completions`
- SDK: `SIEClient.chat_completions(model, messages, *, max_completion_tokens, temperature, ...)` (sie-sdk 0.11.6, `client/sync.py`).
- `ChatRole` in `sie_sdk/types.py` allows `system | user | assistant | tool | developer`, so a system message is permitted for this model. The user-only rule in BUILD_RULES applies to `Qwen3Guard-Gen-4B` only.
- Response: OpenAI shape `choices[0].message.content`, plus optional `request` metering block (read via `src/gate/metering.request_metadata`; absent => `None`).
- Qwen3.5 may emit a `<think>...</think>` block. `narrate` strips it. Live runs on 2026-12-06 returned a `summary` on `/gate` (README "SIE model use" table).

## Decide: `fastino/GLiNER2.5-Decide` via `POST /v1/decisions`
Sources:
- https://superlinked.com/docs/migrate/openai-decisions (endpoint, base URL `https://api.superlinked.com/v1`, question shapes, 400 on overflow, no truncation)
- https://github.com/superlinked/sie/tree/main/examples/decisions-local (contract, 512-token row for GLiNER2.5-Decide, unknown request fields return 400)
- https://raw.githubusercontent.com/superlinked/sie/main/examples/decisions-local/conformance.py (answer fields, 503 `MODEL_LOADING` retry)

Request (sent as JSON, `Authorization: Bearer <SIE_API_KEY>`):
```json
{"model": "fastino/GLiNER2.5-Decide", "input": "<text>",
 "questions": [{"type": "choice", "name": "merge_readiness",
                "instructions": "...", "choices": [{"value": "merge_ready"}, {"value": "needs_review"}, {"value": "block"}]}]}
```
Response answer (`answers` is ordered like `questions`):
`{"type": "choice", "name": ..., "choice": "<value>", "confidence": 0..1, "probabilities": [{"value": ..., "probability": ...}]}`; `usage.input_tokens` is also returned.

Notes:
- sie-sdk 0.11.6 has no `/v1/decisions` method. It has `SIEClient.system_one(...)` (wraps `extract`, mirrors `/v1/systemone`). This module uses a minimal httpx POST to `/v1/decisions` as BUILD_RULES requires.
- Key and base URL: `SIE_API_KEY` and `SIE_BASE_URL` read from `os.environ` at call time (same rules as the SDK adapter: `SIE_BASE_URL` wins, else Serverless when a key exists, else `http://localhost:8080`).
- Cold start: 503 `MODEL_LOADING` with `Retry-After`; retried until `provision_timeout_s` (rules.yaml `demo`).
- Not sent: `X-SIE-Remote: forbid` (unverified for this route), `temperature` (unknown fields return 400).
- State is rendered from an allow-listed set of scalar keys, secret-scrubbed, capped at 1200 chars (512-token row, never truncated server-side).
- Raw response field names for `/v1/decisions` are taken from the OpenAI SDK model validation in `conformance.py`, not from a captured live raw payload. Parsing is strict and fails soft if they differ.
