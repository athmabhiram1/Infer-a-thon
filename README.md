# BlastRadius Gate — SIE-native deterministic PR policy gate + explainer (Track 2)

Workflow: a reviewer opens a pull request on fastapi/fastapi (109k lines, pinned SHA in `targets/fastapi/`); today they eyeball the diff, guess the blast radius, and hope CI catches what they missed. BlastRadius Gate does that triage deterministically instead.
Input: a PR diff (unified diff + file list) from a real repository, via `POST /gate` or CI hook.
Action: returns GREEN (ship) / YELLOW (needs test — remediation agent drafts it, runs pytest in a sandbox, and re-gates) / RED (block) with why + tests-to-run + who-to-tag + evidence bundle.
Proof: every verdict cites changed functions, callers, and test results; `make verify` replays 20 traps + metering check offline; 90-sec demo shows GREEN → RED block → YELLOW-to-GREEN agent fix on real diffs.

Superlinked has permission to republish this project as an example.

`diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
SIE decides verdict (rerank + classify + extract + guard). LLM only narrates. Fail-closed.

- Track: Infer-a-Thon Track 2 (Agentic Engineering: reviewing pull requests)
- Build: Dec 3–7 sprint · Submit by Dec 7 · Mentor Dec 12 · Top-5 Dec 14–15 · Finals Dec 20
- Docs: `PLAN.md` (4-day) · `ARCHITECTURE.md` (4 modules) · `BUILD_RULES.md` (anti-hallucination contract — read first) · **`DECISION.md` (final v2 verdict: what kept/cut — read second)**

## How AI was used (required by Geek Room submission)

Built with AI pair-programming (code assistant + research agents) under human direction.
Human decisions (defensible live): staged SIE policy plane per Superlinked #1044;
SIE-senses/Python-decides split; fail-closed veto chain; cost-vs-random ledger;
all thresholds calibrated on own-traffic, never copied. AI drafted code and ran
literature sweeps; every architectural claim survived falsification review
(see `contradictions-map.md`, hypotheses H1–H4) and is enforced by tests
(`make verify` replays 20 traps + metering 20/20). Team: 1 solo builder, Dec 3–7 sprint.

## License & attribution

Own code: MIT — see `LICENSE`. Every dependency is attributed with its license
in `THIRD-PARTY-NOTICES.md` (licenses verified 2026-12-03; AGPL tools used as
unmodified CI binaries only, never vendored). Model weights are never distributed
(API calls only).

## Quickstart (fresh laptop <5min)

```bash
cp .env.example .env   # add SIE_API_KEY for Serverless, or leave empty for local
make up      # SIE + API + HUD, healthcheck-gated
make demo    # 3 cases: secret BLOCK, injection BLOCK, risky-dep BLOCK/REDACT
make verify  # freezer digest + 20-trap replay + metering 20/20
make evidence# timestamped bundle matching HUD
make down    # stop, keeps sie-hf-cache volume
```

- Local SIE: `http://localhost:8080` (`SIEClient("http://localhost:8080")`)
- Serverless: `SIEClient()` with `SIE_API_KEY` (`https://api.superlinked.com`)
- HUD: `ui/cockpit.html` (static, polls `/v1/_debug/recent`)
- Evidence: `EVIDENCE.md` (80-line cap) + `evidence/evidence.json`

## Repo map

```
Makefile  docker-compose.yml  rules.yaml  requirements.txt  .env.example
src/api/main.py          # FastAPI: POST /gate, GET /healthz /routing /metrics /v1/_debug/recent
src/gate/router.py       # M1 staged router (SIE encode→rerank→extract, Python decides)
src/gate/freeze_leak.py  # M2 freeze + leak scan (manifest digest, cosine>0.92 BLOCK)
src/gate/schemas.py  src/gate/model_registry.py
src/guard/policy.py      # M3 fail-closed policy (allow|redact|block, never LLM grade)
src/ledger/worm.py  src/ledger/evidence.py
src/freezer/freeze.py
scripts/prewarm.py  scripts/demo.py  scripts/verify_chain.py  scripts/build_evidence.py  scripts/calibrate.py
policies/guard.yaml  policies/thresholds.lock.json
evals/golden/  freezer/manifest.json  ledger/audit.jsonl  evidence/
ui/cockpit.html  docs/context7-log.md  docs/RUBRIC-MAP.md  EVIDENCE.md
```

Lane ownership (`BUILD_RULES.md` §5): parallel writers must not cross file sets.

## Why this wins (1 line each)

- **Aligned:** Track 2 + SIE meaningful (encode/score/extract/guard, not single embed) + beyond wrapper + functional + original (see below).
- **Sponsors:** implements Superlinked #1044 staged template, fixes #851 cold-start UX, #390 starvation demo, metering exactness, guard calibration — their open gaps.
- **Judges:** 90-sec demo (GREEN rename / RED auth-bypass / YELLOW shed), 60-sec EVIDENCE.md, replayable `make verify`.
