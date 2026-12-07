# Third-Party Notices

This project (MIT, see `LICENSE`) depends on the following open-source projects.
Licenses verified 2026-12-03 via PyPI metadata + upstream repo LICENSE files
(research log: PLAN.md §7); NumPy's current upstream LICENSE.txt and installed
package metadata checked 2026-12-04. Re-verify with `pip show <pkg>` at build time —
if any license below has changed, update this file before submitting.

## Apache-2.0 (include license text + attribution; no other action)
- `sie-sdk` / SIE server — https://github.com/superlinked/sie — Apache-2.0 (PyPI `sie-sdk` 0.11.6 JSON metadata, license field "Apache-2.0", checked 2026-12-05; pinned in `requirements.txt`)
- `lancedb` — https://github.com/lancedb/lancedb — Apache-2.0 (`LICENSE` at repo root; PyPI classifier "Apache Software License", checked 2026-12-05)
- `detect-secrets` (Yelp) — https://github.com/Yelp/detect-secrets — Apache-2.0
- `bandit` (PyCQA) — https://github.com/PyCQA/bandit — Apache-2.0
- `prometheus-client` — https://github.com/prometheus/client_python — Apache-2.0
- `cosign` (Sigstore) — https://github.com/sigstore/cosign — Apache-2.0 (used as binary, never vendored)
- Full Apache-2.0 text: https://www.apache.org/licenses/LICENSE-2.0

## BSD-3-Clause (keep copyright notices)
- `GitPython` — https://github.com/gitpython-developers/GitPython — BSD-3-Clause
- `networkx` — https://github.com/networkx/networkx — BSD-3-Clause
- `numpy` — https://github.com/numpy/numpy/blob/main/LICENSE.txt — BSD-3-Clause (installed metadata also declares licenses for bundled components)
- `scikit-learn` — https://github.com/scikit-learn/scikit-learn — BSD-3-Clause
- `uvicorn` — https://github.com/encode/uvicorn — BSD-3-Clause
- `httpx` — https://github.com/encode/httpx — BSD-3-Clause

## Dual licensed: Apache-2.0 OR BSD-3-Clause
- `cryptography` — https://github.com/pyca/cryptography — Apache-2.0 OR BSD-3-Clause (installed package metadata: 50.0.1)

## MIT (keep copyright notices)
- `FastAPI` — https://github.com/fastapi/fastapi — MIT
- `PyYAML` — https://github.com/yaml/pyyaml — MIT
- `pytest` — https://github.com/pytest-dev/pytest — MIT
- `gitleaks` (binary only, never vendored) — https://github.com/gitleaks/gitleaks — MIT (v8.30.1 feature-frozen)

## AGPL-3.0 — DO NOT VENDOR
- `trufflehog` — https://github.com/trufflesecurity/trufflehog — AGPL-3.0 since v3.0.
  CI subprocess use only, unmodified binary. Never copy code into this repo.
  Never offer scanning as a network service.

## Web app (`web/package.json`)
Licenses below are the upstream projects' published licenses as known when this file was written; they were
not re-verified against the npm registry in the 2026-12 truth pass. Run `npx license-checker` in `web/`
before redistribution.
- `next`, `react`, `react-dom`, `tailwindcss`, `@tailwindcss/postcss`, `clsx`, `tailwind-merge` — MIT
- `typescript`, `playwright` (dev only, used for screenshots) — Apache-2.0
- `@types/node`, `@types/react`, `@types/react-dom` (dev only, type definitions from DefinitelyTyped) — MIT
- Transitive npm packages are not individually audited here.

## Binaries: scope in this repository
`cosign`, `gitleaks` and `trufflehog` are optional external binaries, not pip or npm packages. The current
`Dockerfile` does not install them, so the running API has no cosign (decision bundles use the unsigned
fallback) and no gitleaks/trufflehog. They are listed for the case where a user installs them separately.

## Transitive dependencies and scope
Every direct package in `requirements.txt` is listed above (sie-sdk, cryptography, fastapi, uvicorn, pyyaml,
httpx, pytest, detect-secrets, bandit, networkx, GitPython, lancedb, scikit-learn, prometheus-client, numpy).
Transitive dependencies (for example `pydantic`, `starlette`, and the `sie-sdk` requirements `aiohttp`,
`msgpack`, `pillow`, `websockets`) are not individually audited here; run `pip-licenses` before redistribution.

## Model weights (never distributed — API calls only, no action beyond noting)
- Served via SIE (`BAAI/bge-m3`, `Qwen/Qwen3-Reranker-4B` (+0.6B cheap alt),
  `fastino/gliner2-large-v1` (incl. PII labels), `Qwen/Qwen3Guard-Gen-4B`,
  `Qwen/Qwen3.5-4B`, `Qwen/Qwen3.8-27B-FP8`, `knowledgator/gliclass-instruct-large-v1.0`,
  `fastino/GLiNER2.5-Decide`, `ibm-granite/granite-guardian-3.0-2b`). Verified present on Serverless 2026-12-04
  (`evals/sie_models_live.json`); six of them (bge-m3, Qwen3-Reranker-4B, gliner2-large-v1, Qwen3Guard-Gen-4B,
  Qwen3.5-4B, GLiNER2.5-Decide) were called live on 2026-12-06 (`demo/EXPECTED-RESULTS.md`). NOT on Serverless (do not reference):
  `BAAI/bge-reranker-v2-m3`, `gliclass-large-v3*`, `urchade/gliner_multi-v2.1`,
  `superlinked/pii-redact`, `zai-org/GLM-5.3-Flash`.
  Each model carries its own license — see https://superlinked.com/models per-model page.
  Re-check any model you self-host. No weights are committed (`sie-hf-cache/` is gitignored).
