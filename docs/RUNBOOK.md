# BatonGate runbook (Docker, Windows PowerShell)

Default stack = the `api` container only. It calls SIE **Serverless** (https://api.superlinked.com) with your key, so every SIE call is real. The local CPU `sie-server` cannot run the 4B+ guard/rerank/GLiNER2 models (BUILD_RULES section 2), so it is an optional profile.

## Setup
1. `Copy-Item .env.example .env`, then set `SIE_API_KEY=` in `.env`. Never commit `.env`.
2. Leave `SIE_BASE_URL` empty. `src/gate/sie_client.py` then uses the Serverless SDK defaults when `SIE_API_KEY` is set. Compose forces `SIE_BASE_URL` from `BATONGATE_SIE_BASE_URL` (empty by default), so a stale value in `.env` cannot redirect to localhost.

## Env vars
| Var | Purpose |
|---|---|
| `SIE_API_KEY` | Required. Serverless key. Passed to the container via `env_file`, never baked into the image. |
| `BATONGATE_SIE_BASE_URL` | Empty = Serverless. `http://sie:8080` only with the `local-sie` profile. |
| `BATONGATE_API_PORT` | Host port for the API (default 8000). |
| `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN`, `BATONGATE_NAMESPACE` | SRE approval flow. |

## Commands
| Task | PowerShell / docker compose | make |
|---|---|---|
| Build and start, wait healthy | `docker compose up -d --build --wait` | `make up` |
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
- `/healthz` shows `loaded:false` until `scripts/prewarm.py` has run (`make prewarm`). First Serverless calls may return 503 PROVISIONING; the SDK retries.