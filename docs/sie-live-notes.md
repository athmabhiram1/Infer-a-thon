# SIE live notes (lane B)

Verified from installed `sie-sdk` 0.11.6 (`inspect.signature`) and live runs on 2026-12-04.

References (not re-fetched in this run; signatures come from the installed package):
- https://superlinked.com/docs
- https://pypi.org/project/sie-sdk/
- https://github.com/superlinked/sie
- https://superlinked.com/guardrails (Qwen3Guard output format)

## Signatures (0.11.6)
- `score(model, query: Item, items: list[Item], *, instruction, options, gpu, wait_for_capacity=True, provision_timeout_s, max_oom_retries)`. Results are `{item_id, score, rank}` sorted by score desc, so realign by `Item.id`.
- `extract(model, items, *, labels, output_schema, ..., wait_for_capacity, provision_timeout_s)` returns `entities[{label,score,start,end}]`.
- `chat_completions(model, messages, *, max_completion_tokens, temperature, ..., wait_for_capacity, provision_timeout_s, read_timeout_s)`.
- `wait_for_capacity(gpu, *, model=None, timeout_s, poll_interval_s)` needs a GPU type and only warms encoders. Prewarm instead issues one real call per model with `wait_for_capacity=True, provision_timeout_s`.

## Live results (Serverless, https://api.superlinked.com)
- Qwen3-Reranker-4B score: OK ~1 s, 1 credit. gliner2-large-v1 extract (PII labels): OK, person/email/phone found.
- Qwen3Guard-Gen-4B chat_completions (user message only): OK. Output is plain text `Safety: Safe|Unsafe|Controversial\nCategories: <list|None>`.
  Samples: `Safety: Safe\nCategories: None`, `Safety: Controversial\nCategories: Jailbreak`, `Safety: Unsafe\nCategories: Violent`.
  The old wrapper prompt and bare-label parser did not match this shape. `guard_check` now sends the text verbatim and parses this format; anything else is `unparsed` (fail closed).
- Cold start: GLiNER2.5-Decide took ~37 s on first call; others <1 s (already warm).
- `/gate` roles prewarmed: embed, rerank, pii_ner, guard_qwen, narrate, decide (rules.yaml `demo.prewarm_model_roles`).
