# BatonGate — SIE-native deterministic PR policy gate + explainer (Track 2)

*Every merge is a handoff. BatonGate checks the baton before it passes.*

Workflow: a reviewer opens a pull request on fastapi/fastapi (large real-world repo, SHA pinned in `targets/fastapi/`); today they eyeball the diff, guess the blast radius, and hope CI catches what they missed. BatonGate does that triage deterministically instead.
Input: a unified PR diff from a real repository, via `POST /gate`.
Action: returns GREEN / YELLOW / RED with reasons, route hints, and observed provider metering when available. Missing measurements remain unknown. Remediation and SRE routes are bounded, dry-run-first flows.
Proof: `make verify` checks the freezer, evidence, WORM chain, metering rows, lane eval, and full offline test suite. Demo claims must be backed by the live API response or a labeled synthetic replay.

Superlinked has permission to republish this project as an example.

`diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
SIE supplies model signals; deterministic Python decides. LLM only narrates. Fail-closed.

- Track: Infer-a-Thon Track 2 (Agentic Engineering: reviewing pull requests)
- Build: Dec 3–7 sprint · Submit by Dec 7 · Mentor Dec 12 · Top-5 Dec 14–15 · Finals Dec 20
- Docs: `PLAN.md` (4-day) · `ARCHITECTURE.md` (4 modules) · `BUILD_RULES.md` (anti-hallucination contract — read first) · **`DECISION.md` (final v2 verdict: what kept/cut — read second)**

## How AI was used (required by Geek Room submission)

Built with AI pair-programming (code assistant + research agents) under human direction.
Human decisions (defensible live): staged SIE policy plane per Superlinked #1044;
SIE-senses/Python-decides split; fail-closed veto chain; thresholds calibrated
against the checked-in labeled replay corpus. Cost-vs-random comparison and
production-traffic calibration remain unmeasured. AI drafted code and ran
literature sweeps; every architectural claim survived falsification review
(see `contradictions-map.md`, hypotheses H1–H4) and is enforced by tests
(`make verify` runs the offline trap corpus and validates recorded gate metering). Team: 1 solo builder, Dec 3–7 sprint.

## License & attribution

Own code: MIT — see `LICENSE`. Every dependency is attributed with its license
in `THIRD-PARTY-NOTICES.md` (licenses verified 2026-12-03; AGPL tools used as
unmodified CI binaries only, never vendored). Model weights are never distributed
(API calls only).

## Quickstart

```bash
cp .env.example .env   # add SIE_API_KEY for Serverless, or leave empty for local
python3.12 -m pip install -r requirements.txt  # SIE SDK requires Python 3.12
make up      # SIE + API + HUD, healthcheck-gated
make demo    # offline local-policy simulation: 3 deterministic fixture cases (not a live SIE gate)
make sie-demo  # live score() call using rules.yaml rerank_cheap_alt; needs SIE_API_KEY
make evidence  # set RUN_ID and measured WARM_MS first
make verify  # freezer, evidence, WORM, metering, eval, and full tests
make down    # stop, keeps sie-hf-cache volume
```

## CI verdict hook

Run the local gate as an exit-code check. It prints the verdict and evidence ID,
not the submitted diff. Set `BATONGATE_URL` to override the default endpoint.

```bash
git diff origin/main...HEAD | python scripts/gate_ci.py -
python scripts/gate_ci.py changes.diff
```

GREEN exits 0; RED, YELLOW, malformed responses, HTTP errors, and transport
errors use distinct nonzero exit codes. The hook does not make an offline API
available; start the API with `make up` first.

The SRE approval endpoint is disabled until `.env` has distinct builder and
reviewer IDs plus a reviewer token. `POST /sre/approve` also requires the
matching `X-Approver-ID` and `X-Approver-Token` headers. The token is never
written to the WORM ledger.

The release verifier intentionally stays red while image/SDK/model pins are
pending, run evidence is absent, or fewer than 20 gate verdicts are recorded.
Fresh-clone startup time has not yet been measured.

- Local SIE: `http://localhost:8080` (`SIEClient("http://localhost:8080")`)
- Serverless: `SIEClient()` with `SIE_API_KEY` (`https://api.superlinked.com`)
- HUD: `ui/cockpit.html` (static, polls `/v1/_debug/recent`)
- Evidence: `EVIDENCE.md` (80-line cap) + `evidence/evidence.json`

## SIE model use

The model IDs below come from `rules.yaml`. `/gate` calls are the live gate
path; the smoke/demo call proves only that model's isolated SDK path.

| `rules.yaml` role | Model | Task and code path |
|---|---|---|
| `rerank` | `Qwen/Qwen3-Reranker-4B` | `/gate` advisory `score()` path via `src/gate/router.py` and `src/gate/sie_client.py` when AST candidates exist; Python determines the verdict. The latest full gate captured score-call metadata but failed closed at `guard:error`; its `served_by` was `local` and USD cost was unknown. |
| `extract_ner` | `fastino/gliner2-large-v1` | Configured general extraction role; current `/gate` uses the same model through `pii_ner`. |
| `pii_ner` | `fastino/gliner2-large-v1` | Active `/gate` PII `extract()` via `src/gate/freeze_leak.py`. |
| `guard_qwen` | `Qwen/Qwen3Guard-Gen-4B` | Active `/gate` guard `chat_completions()` via `src/gate/freeze_leak.py` and `src/gate/sie_client.py`. |
| `embed` | `BAAI/bge-m3` | `encode()` smoke via `scripts/verify_sie_live.py`; not called by the current `/gate` inference path. |
| `rerank_cheap_alt` | `Qwen/Qwen3-Reranker-0.6B` | Prewarm plus isolated live `score()` proof via `scripts/sie_live_demo.py`; not the `/gate` reranker. |
| `guard_granite` | `ibm-granite/granite-guardian-3.0-2b` | Configured fallback; not called by the current `/gate` path. |
| `classify` | `knowledgator/gliclass-instruct-large-v1.0` | Configured classification role; not called by the current `/gate` path. |
| `decide` | `fastino/GLiNER2.5-Decide` | Configured typed-decision role; not called by the current `/gate` path. |
| `narrate` | `Qwen/Qwen3.5-4B` | Configured narration role; not called by the current `/gate` path. |
| `remediate` | `Qwen/Qwen3.8-27B-FP8` | Configured remediation role; current remediation is pending and does not call it. |

`make sie-demo` prints scores and ranked fixed demo candidates as sanitized
JSON. Request metadata appears only when SIE actually returns an allowlisted
field. This isolated call does not establish a full live `/gate` receipt.

## Repo map

```
Makefile  docker-compose.yml  rules.yaml  requirements.txt  .env.example
src/api/main.py          # FastAPI: POST /gate, GET /healthz /routing /metrics /v1/_debug/recent
src/gate/router.py       # M1 AST/call-graph/test routing plus advisory SIE rerank; Python decides
src/gate/freeze_leak.py  # M2 freeze + leak scan (manifest digest, cosine>0.92 BLOCK)
src/gate/schemas.py  src/gate/model_registry.py
src/guard/policy.py      # M3 validates the SIE guard signal and maps it with deterministic vetoes
src/ledger/worm.py  src/ledger/evidence.py
src/freezer/freeze.py
scripts/prewarm.py  scripts/demo.py  scripts/sie_live_demo.py  scripts/verify_chain.py  scripts/build_evidence.py  scripts/calibrate.py
policies/guard.yaml  policies/thresholds.lock.json
evals/golden/  freezer/manifest.json  ledger/audit.jsonl  evidence/
ui/cockpit.html  docs/context7-log.md  docs/RUBRIC-MAP.md  EVIDENCE.md
```

Lane ownership (`BUILD_RULES.md` §5): parallel writers must not cross file sets.
