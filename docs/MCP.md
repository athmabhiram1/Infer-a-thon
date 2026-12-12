# BatonGate MCP server (optional)

A read-only [MCP](https://modelcontextprotocol.io) stdio server over BatonGate's
triage and gate code. Every tool takes one unified diff as text (`diff`, max 1 MB
counted in UTF-8 bytes) and returns a small JSON object with a `metering` block.
The diff, the leak corpus text and matched PII values are never returned. No tool
writes to disk or takes a file path.

## Tools

| Tool | Network | Returns |
|---|---|---|
| `changed_files` | no | paths, status, binary flag, added/removed counts |
| `classify_paths` | no | class per path (lockfile, manifest, ci, tests, docs, auth, source); optional `paths` list |
| `blast_radius` | no | changed Python functions and the functions that call them |
| `map_tests` | no | tests to run, and whether source changed without tests; optional `inventory` of pytest node ids |
| `guard_diff` | **SIE** | `freeze_or_pass`: guard label, PII label names, action, reasons, models |
| `leak_score` | **SIE** | `leak_scan` with bge-m3 against `evals/leak/eval_set.jsonl`: score, verdict, threshold, nearest corpus id, verbatim hit count |

All tools are annotated `readOnlyHint: true`, `destructiveHint: false`,
`idempotentHint: true`. Only `guard_diff` and `leak_score` have
`openWorldHint: true`.

Metering: local tools report `credits_debited: 0` and no calls. SIE tools return
the sanitized per-request receipts SIE sent back; `credits_debited` is their sum,
or `null` if any receipt lacked a credit figure. Nothing is estimated. If a
decision is made locally before any SIE request (a secret in `guard_diff`, a
verbatim match in `leak_score`), metering shows zero receipts and says so.

`guard_diff` limitation: `freeze_or_pass` reports `guard_label: "error"` and
reason `guard_error` both when the guard call fails and when the guard votes
unsafe or controversial. The tool returns what the gate exposes and adds a
`guard_note` saying the two cases cannot be told apart.

## Key handling

`guard_diff` and `leak_score` need `SIE_API_KEY` (or `SIE_BASE_URL` for a
self-hosted SIE server). The server reads them from its environment. If unset, it
falls back to a `.env` file, reading only those two names:

1. `.env` in the checkout that contains the running `src` package;
2. if that checkout is a git worktree, `.env` in the main working tree.

Environment values win over files. Without a key, the SIE tools return a tool
error that says what to set; the four local tools keep working. The SIE client is
built only when an SIE tool is called, so listing tools is instant and offline.

## Install and run

```powershell
pip install -r requirements.txt -r requirements-mcp.txt   # mcp==2.3.0, Python 3.10+
python -m src.mcp.server                                  # run from the repo root; stdio
```

Without the `mcp` package the command prints an install hint and exits with code 2.

Docker (not started by `docker compose up`; passes `SIE_API_KEY`/`SIE_BASE_URL`
through from your shell):

```powershell
docker compose --profile mcp run --rm -T mcp
```

## opencode

`opencode.json` in your project (opencode 2.x puts servers under `mcp.servers`;
use absolute paths and the Python that has `requirements-mcp.txt` installed):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "batongate": {
        "type": "local",
        "command": ["/path/to/repo/.venv/Scripts/python.exe", "-m", "src.mcp.server"],
        "cwd": "/path/to/repo",
        "environment": { "PYTHONPATH": "/path/to/repo" },
        "protocol": "2026-07-28"
      }
    }
  }
}
```

`protocol` pins the version mcp 2.3.0 speaks. With opencode 2.4.5 the default
`auto` once failed the handshake ("connection is serving the 2026-07-28
protocol... Set \"protocol\" for this server") and later connected; pinning it
connected every time. Use `"disabled": true` to switch the server off.

## Verify in 30 seconds

```powershell
opencode mcp list
#   ✓ batongate   connected
python -m pytest -q tests/test_mcp_server.py tests/test_mcp_sie_tools.py
python -c "from src.mcp.server import changed_files as f; print(f(open('fixtures/prs/fastapi-16802-clean.diff', encoding='utf-8').read())['count'])"
```

The tests are offline (fake SIE clients) and include a real stdio round trip.
The last line runs a local tool with no key and no network.

## Demo script (3 prompts)

1. "Use batongate `changed_files` and `classify_paths` on this diff and tell me
   what kind of change it is." (paste `fixtures/prs/fastapi-11560-risky.diff`)
2. "Run batongate `guard_diff` on the same diff. Which PII label names did it
   find, what is the action, and what did it cost in credits?"
3. "Run batongate `leak_score` on this diff (the `PARA-001-ratelimit` diff from
   `evals/leak/paraphrase_cases.jsonl`). Is it contaminated, and which corpus id
   is nearest?" Expected: `contaminated`, score about 0.967, nearest `SYN-001`.

## Other clients

- Kiro (`.kiro/settings/mcp.json`):
  `{"mcpServers": {"batongate": {"command": "/path/to/python", "args": ["-m", "src.mcp.server"], "cwd": "/path/to/repo", "env": {"PYTHONPATH": "/path/to/repo"}}}}`
- Claude Code (run in the repo root):
  `claude mcp add batongate --env PYTHONPATH=/path/to/repo -- /path/to/python -m src.mcp.server`
