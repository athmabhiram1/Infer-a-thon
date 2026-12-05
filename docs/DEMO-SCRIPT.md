# BatonGate 90-second demo: claims with provenance

Keep the URL bar visible. The only claim about a live verdict is the JSON that
the running API returns. The runner prints that JSON as `API returned (not
scripted)` and fails instead of inventing a result.

`make demo` is separate: it is an offline local-policy simulation over three
deterministic fixtures, not a live SIE or `/gate` demonstration.

## Source legend

- **Verified repository fact:** a statement backed by a checked-in source named
  below.
- **Synthetic / injected replay:** local exercise input; it is not an upstream
  PR diff or a claim about upstream behavior.
- **Illustrative:** a visual aid only. Replace it with a ledger/evidence value
  before presenting it as measured.

## Setup before recording

Docker runs the API against SIE Serverless (see `docs/RUNBOOK.md`):
`docker compose up -d --build --wait`, then `python scripts/prewarm.py`. Show the
SIE calls on screen: the prewarm output, `python scripts/sie_live_demo.py`, and
the `/gate` response. Never show `.env` or the key. Leak scan, narration and
decide are not called by `/gate`; do not present them as live gate features.

## Beats

### Live SIE score proof (capture separately from the 90-second gate demo)

With `.env` configured, run `make sie-demo` and capture the command and its
sanitized JSON output in the recording. The output demonstrates one live
`client.score()` call using `Qwen/Qwen3-Reranker-0.6B` from
`rules.yaml:models.rerank_cheap_alt` over two fixed benign candidates. Explain
that the cheap alternate is a smoke/demo model, while `/gate` uses the
configured 4B reranker. Capture only the printed JSON; do not show `.env`, an
API key, or the submitted diff. State that this is an isolated reranker proof,
not a full `/gate` run, and do not infer USD cost or provider when those fields
are absent. The video and full `/gate` receipt remain pending until actually
recorded and preserved in `EVIDENCE.md`.

| Time | Screen and narration | Provenance rule |
|---|---|---|
| 0:00-0:15 | Run `demo/90sec.sh`. The clean-candidate replay payload is explicitly synthetic/injected. Read the returned verdict; do not preannounce GREEN. | The checked-in plan records `fastapi#16802` as a verified showcase reference, but the runner does not fetch or replay its upstream patch. |
| 0:15-0:35 | Show the synthetic auth-guard exercise. The fetched [#11560 diff](https://github.com/fastapi/fastapi/pull/11560/files) adds a helper that returns the parsed bearer parameter without checking it is non-empty. Say exactly: "guard missing from fetched code." | `fixtures/fastapi-11560/README.md` and the linked upstream diff. The local exercise is synthetic. Do **not** claim a live 200 or say the upstream PR contains the synthetic payload. |
| 0:35-0:55 | Show the synthetic `cart_total` coverage exercise and the API result. Remediation is parked for human review because no target tree, patch application, or full re-gate evidence is available. | Do not claim a YELLOW-to-GREEN remediation. The runner does not apply a candidate or manufacture a passing test. |
| 0:55-1:15 | Show the SRE dry-run only when its API route, authenticated reviewer receipt, and linked WORM entries are live. Configure distinct `BATONGATE_BUILDER_ID` and `BATONGATE_APPROVER_ID` values plus `BATONGATE_APPROVER_TOKEN`; otherwise state that the beat is unavailable and skip it. | Never simulate an approval or a re-gate success in the live runner. The approval credential must not appear on screen or in the ledger. |
| 1:15-1:30 | Show `/v1/_debug/recent`, then run `make verify`. Read costs, routing, readiness, and hashes only from its live evidence/ledger output. | Missing fields are unknown, not zero or a placeholder. |

## Verified FastAPI fact boundary

The current GitHub record lists #11560 as open, and its fetched diff adds an
`OAuth2ClientCredentials` helper whose `__call__` returns the parsed bearer
parameter without checking that it is non-empty. The supported wording is
exactly **“guard missing from fetched code.”** This is a static source finding;
it does not establish a live HTTP response or status. The checked-in offline
fixture is synthetic and tests only the harness path. `scripts/repro_empty_bearer.py`
may check current upstream behavior when network access is available; report its
actual output separately from the static diff finding.

## Cost, readiness, and redaction

- Do not display a readiness score, `loaded` state, Retry-After, cost, or
  counterfactual value unless the displayed live API/evidence record supplies it.
- Render secrets as `[REDACTED]`; do not paste a fixture secret into the HUD or
  speaker notes.
- The narrator may explain that deterministic policy decides and an LLM may
  narrate. Do not attribute a verdict to narration.

## Fallback

Before presenting, set `REPLAY_URL` to a prepared recording. If `/healthz`, a
gate call, or the debug endpoint fails, `demo/90sec.sh` exits with status 2 and
prints the recording location. Say: "The live API is unavailable; I am switching
to the labeled recording." Do not say the recording has the same hashes or
verdicts unless its evidence bundle proves that statement.

## Judge answers

**Does the LLM decide?** The SIE guard returns a constrained safety signal;
Python validates it and applies deterministic vetoes to choose the final action
and gate color. The separate narrator only summarizes. An evidence record must
substantiate any claim about a particular run.

**Did FastAPI return 200 for an empty Bearer token?** We do not claim that.
The fetched #11560 code has no empty-token check; say “guard missing from fetched
code.” The offline fixture is synthetic and is not a live response.

**Where did that number come from?** If it is not on the displayed ledger or
evidence record, it is illustrative and should not be used as a measurement.
