# OSS REUSE (final, ranked) — steal depth, not decoration
Star counts verified live 2026-12-03 via shields.io. Hard bar: >1000★ or it doesn't ship.
FAIL found + fixed: sigstore-python (342★) → cosign binary (6.5k★). prometheus path corrected to prometheus/client_python (4.4k★).

Budget: 16.5h / 23.5h. Order: 3→1→2→4→8→6→5→7. Kill list at bottom.
Rule: deterministic Python decides, SIE senses, LLM narrates. Any lib that flips verdicts via LLM is rejected.

## #1 detect-secrets (Apache-2.0, Yelp) — 1.5h
Deterministic secret veto → BLOCK + `[REDACTED]` SARIF, never forward raw.
Use: `SecretsCollection.scan_diff` on PR diff only (no baseline worship).
Touches: `src/guard/policy.py::secret_veto()`, `policies/guard.yaml`, `evals/golden/` (10 secret traps).
Drop: fallback to baked regex if `scan_diff` >200ms/PR at hr1.
Falsification: skip if eval has zero secret-bearing diffs (then it's theater).

## #2 bandit (Apache-2.0, PyCQA) — 1.5h
AST-plugin SAST veto: `os.system|subprocess|eval|pickle|rm -rf|pip install *==*` → BLOCK with CWE + line (JSON output, severity≥medium).
Touches: `src/guard/policy.py` (subprocess on changed-file set), `policies/guard.yaml`, `evals/golden/` (10 injection/exec traps).
Drop: regex-only if JSON flaky by hr2 or adds >1s. Do NOT install semgrep (breaks 5-min boot; Bandit is pure-pip).
Falsification: skip if guard path is docs-only with no executable code.

## #3 networkx + stdlib ast (BSD-3) — 2.5h — THE MOAT, never cut
`ast` changed-funcs + `DiGraph` transitive callers → `{blast_radius, tests[], owner, margin}`.
Distinguishes rename-12-lines (2 display callers → GREEN) from auth-bypass-1-line (login→checkout→pay → RED).
Touches: `src/gate/router.py` ONLY (`build_graph()`, `blast_radius()`, `select_tests()` via `pytest --collect-only`), `src/gate/schemas.py`, `tests/test_router.py`.
Multi-lang later: add tree-sitter (D8+). Week-1 Python-only ships.

## #4 GitPython (BSD-3) — 1.0h
Cold-start brief + owner tagging with zero history: `merge-base..head` diff, `blame` → who-to-tag, import-graph top-5.
Enables YELLOW cold-start demo (`git init`, no history → still useful verdict).
Touches: `src/gate/router.py` (`owner_from_blame()`, `cold_brief()`), `scripts/demo.py`, `src/api/main.py` (owner field).
Drop: `git` subprocess if import >300ms. Interface identical.

## #5 lancedb (Apache-2.0, embedded, no server) — 3.0h
File-local exemplar kNN gating the rerank ladder. `bge-m3` vectors → `tbl.search().limit(5)` past-fixes.
Rerank stays advisory-log until `data/exemplars.jsonl` n≥300, then promotes to plan hint with margin.
Touches: `src/gate/router.py`, `src/gate/model_registry.py` (pin 1024-dim), `data/exemplars.jsonl` (cap 40/route, cos≥0.95 dedup), `rules.yaml`.
Drop: SQLite-cosine brute force if install >45min or ARM wheel breaks. n<200 by D3 → rerank advisory, NO verdict weight.

## #6 scikit-learn (BSD-3, metrics + sweep only) — 2.0h
`scripts/calibrate.py` sweeps 0.1–0.95 → per-policy operating point + `precision@80%-recall` + `thresholds.lock.json`.
Turns guard thresholds from magic numbers into replayable lockfile.
Touches: `scripts/calibrate.py`, `policies/guard.yaml` → `thresholds.lock.json`, `evals/golden/` (60+60 split).
Drop: PNG worship, keep CSV+lockfile. <120 labeled diffs by D4 → ship defaults + `SLO_MISS` flag.

## #7 cosign (Sigstore, 6.5k★) — 3.5h — SWAPPED IN: sigstore-python has 342★, fails the >1000 bar
Keyless OIDC + Rekor → `evidence/DECISION_ID.json` (`$schema: blastRadius/v1` + `policy_hash`) unforgeable. `make verify` offline.
Use the cosign BINARY (never the sub-1k python lib): `cosign sign-blob evidence.json --bundle artifact.sigstore.json` + `cosign verify-blob` in `scripts/verify_chain.py`. GH Actions ambient signing, no key to manage.
Touches: `src/ledger/evidence.py` (`pack()`+`sign()`), `src/ledger/worm.py`, `src/freezer/freeze.py`, `evidence/`, `scripts/build_evidence.py`.
Drop: local `ed25519` (stdlib `cryptography`) if OIDC/Rekor needs network on demo floor or >1h to first bundle.

## #8 prometheus_client (Apache-2.0) — 1.5h
SLO proof without starvation theater: `queue_wait p50/p95`, `served_by` counter, `guard_blocks_total`, `$/verdict` → `GET /metrics` + HUD ticker.
Replaces 5h custom fair-scheduler with 30 lines.
Touches: `src/api/main.py` (`/metrics`, `X-BlastRadius-Route`, ring buffer), `src/ledger/worm.py`, `ui/cockpit.html` (ticker row).
Drop: custom scheduler forever. Bikeshed >30min → plain JSON `/metrics`.

## KILL LIST (do not install)
`langchain, llama-index, gradio, streamlit, rich, tailwind` (chrome) · `semgrep` (heavier than Bandit) · `gitleaks` (dupes #1) · `presidio/spacy` (400MB CUDA) · `docling/siglip` (CUDA 4-min cold, zero image diffs) · `text2sql/27B-agent` (violates invariants) · custom fair-scheduler/starvation-flood · `tree-sitter` week-1 (defer to D8+ multi-lang) · full SLSA/in-toto layout (cite upgrade path, ship Sigstore).

## SIE ecosystem reuse (no-rebuild list)
- `sie-sdk` patterns verbatim: `SIEClient`, `Item`, hybrid `output_types=["dense","sparse"]`, `Calls.call` retry wrapper, `WAIT_S` cold wait.
- Cookbook: `match_alerts_to_runbooks` (normalize→partition→group→judge→check_note), `route_coding_tasks` (Decide router + Workspace jail + credit ledger), `screen_assistant_prompts` (regex-first→OCR→markers→guard→decide), `check_citations` (rerank→strict JSON→Python quote check). Reuse wiring, never data/thresholds (retune; swaps prove drift).
- `sie-mcp` 8 tools + `sie-qdrant`/`sie-haystack` adapters instead of hand-rolled vector DB. SIE = inference, Qdrant/Haystack = storage.
- Disqualification guard: cookbook is starter, not submission — new domain + new data + new thresholds + runs/ honesty.
