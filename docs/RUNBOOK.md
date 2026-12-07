# BatonGate runbook (Docker, Windows PowerShell)

Full-stack path (one command): `docker compose up -d --build` starts `api`, `web`, and the one-shot `prewarm` (which warms SIE models against the healthy API, then exits; no host Python needed). Every SIE call goes to SIE **Serverless** (https://api.superlinked.com) with your key, so every SIE call is real. The local CPU `sie-server` cannot run the 4B+ guard/rerank/GLiNER2 models (BUILD_RULES section 2), so it is an optional profile.

## Setup
1. `Copy-Item .env.example .env`, then set `SIE_API_KEY=` in `.env`. Never commit `.env`.
2. Leave `SIE_BASE_URL` empty. `src/gate/sie_client.py` then uses the Serverless SDK defaults when `SIE_API_KEY` is set. Compose forces `SIE_BASE_URL` from `BATONGATE_SIE_BASE_URL` (empty by default), so a stale value in `.env` cannot redirect to localhost.

## Env vars
| Var | Purpose |
|---|---|
| `SIE_API_KEY` | Required. Serverless key. Passed to the container via `env_file`, never baked into the image. |
| `BATONGATE_SIE_BASE_URL` | Empty = Serverless. `http://sie:8080` only with the `local-sie` profile. |
| `BATONGATE_API_PORT` | Host port for the API (default 8000). |
| `BATONGATE_API_URL` | Server-side `/api/gate/*` proxy origin for the `web` service, baked at web build time (non-secret). Compose passes `http://api:8000` (service DNS inside the network); a host `docker build ./web` defaults to `http://localhost:8000` (see `web/next.config.ts`). Set it before building if your API is on another port. |
| `BATONGATE_WEB_PORT` | Host port for the `web` service (default 3000). |
| `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN`, `BATONGATE_NAMESPACE` | SRE approval flow. |

## Commands
| Task | PowerShell / docker compose | make |
|---|---|---|
| Build and start, wait healthy | `docker compose up -d --build --wait` | `make up` |
| Full stack (api + prewarm + web) | `docker compose up -d --build` | |
| API only | `docker compose up -d --build --wait api` | |
| Prewarm (host Python) | `python scripts/prewarm.py` (needs `py -3.12 -m pip install -r requirements.txt` for sie-sdk) | `make prewarm` |
| Prewarm (no host Python) | `docker compose up prewarm` (one-shot container; spends Serverless credits) | |
| Status | `docker compose ps` | `make ps` |
| Logs | `docker compose logs -f --tail=100 api` | `make logs` |
| Health | `Invoke-RestMethod http://localhost:8000/healthz` | |
| Stop | `docker compose down` | `make down` |
| Local SIE (small encoders only) | `$env:BATONGATE_SIE_BASE_URL='http://sie:8080'; docker compose --profile local-sie up -d --build` | |
| Port 8000 busy | `$env:BATONGATE_API_PORT='8001'; docker compose up -d --build --wait` | |

`make` is optional on Windows; use the docker compose column.

## Check the key without printing it
`docker compose exec -T api sh -c 'echo key_len=${#SIE_API_KEY}'`

## Persistence
`./ledger`, `./evidence`, `./logs` are bind-mounted to `/app/...`. The container runs as uid 10001; on Docker Desktop for Windows the bind mounts are writable and the WORM `chmod 444` works (verified). Delete read-only ledger files on the host with `Remove-Item -Force`.

## Troubleshooting
- `port is already allocated`: another project holds 8000. Use `BATONGATE_API_PORT`.
- `/healthz` shows `loaded:false` until `scripts/prewarm.py` has run (`make prewarm`, or the containerized one-shot `docker compose up prewarm` if host Python is not set up). First Serverless calls may return 503 PROVISIONING; the SDK retries.