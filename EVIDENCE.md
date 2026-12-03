# BatonGate — receipts, not promises
> 80-line cap — verified only, no invented sources
Live: <fill after deploy> | Video (90s): <link> | Commit: <sha>

## Claim → Receipt (don't trust, verify)
| # | Claim | Receipt |
|---|---|---|
| 1 | Gate = staged policy-set behind extract (S1 every item, top-k→S2, fusion, shed) | `https://github.com/superlinked/sie/issues/1044` |
| 2 | Cold: GLiNER 21.3s→503 Retry-After:60; embed 25s; available≠loaded | `https://github.com/superlinked/sie/issues/851` |
| 3 | Starvation: big label-group waits minutes; shed, don't queue | `https://github.com/superlinked/sie/issues/390` |
| 4 | SDK: `SIEClient("http://localhost:8080")`, `wait_for_capacity`, `remote="forbid"` | `https://superlinked.com/docs/reference/sdk` |
| 5 | Server: cpu-default image + `sie-hf-cache` volume, models load on first request | `https://superlinked.com/docs/quickstart` |
| 6 | Sonar AI gate = 6 new-code conds; Community main-only (post-merge) | SonarQube AI assurance docs |
| 7 | RouteLLM 85%: collapses vs matched random (LiteLLM <50% win) | `https://docs.litellm.ai/docs/proxy/auto_routing_benchmark` |
| 8 | Cursor 63% retrieved: strict harness −14 to −20pts | `https://cursor.com/blog/reward-hacking-coding-benchmarks` |
| 9 | GuardFall: 10/11 agents bypassed; shell-parse-before-decide blocks | Adversa AI 2026-06-30 + CSA note |
| 10 | SWE-Gate: 34% functional passes fail constraints | `https://arxiv.org/html/2609.04167v1` |

## Visuals (3 max)
1. `hud-blocked.png` — red row + expanded receipts
2. `hud-fixed.png` — same PR green SHIP after fix
3. `p95-ticker.png` — p50/p95 + $ total

## Rubric map
See `docs/RUBRIC-MAP.md`.

## Repro (2 cmds)
```bash
curl -s localhost:8000/api/healthz
curl -s -X POST localhost:8000/gate -H 'Content-Type: application/json' -d '{"diff":"rename a"}'
```
