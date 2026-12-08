# BatonGate MCP server (optional)

A thin, read-only [MCP](https://modelcontextprotocol.io) stdio server over the
deterministic triage tools in `src/agent/tools.py`. It needs no SIE key and makes
no network calls.

## Tools

Each tool takes the unified diff as text (`diff`, max 1 MB) and returns a small
JSON object. The diff itself is never echoed back.

| Tool | Extra input | Returns |
|---|---|---|
| `changed_files` | none | changed paths, status, binary flag, added/removed counts |
| `classify_paths` | `paths` (optional list) | class per path (lockfile, manifest, ci, tests, docs, auth, source) |
| `blast_radius` | none | changed Python functions and functions affected by them |
| `map_tests` | `inventory` (optional pytest node ids) | tests to run, and whether source changed without tests |

## Install and run

`mcp` is not in `requirements.txt`. Install the pinned version separately (Python 3.10+):

```powershell
pip install -r requirements-mcp.txt
python -m src.mcp.server      # speaks MCP over stdin/stdout
```

Without the package, the command prints an install hint to stderr and exits with code 2.

Docker (not started by default `docker compose up`):

```powershell
docker compose --profile mcp run --rm -T mcp
```

## Client configuration

Claude Desktop / Claude Code (`mcpServers`), Kiro (`.kiro/settings/mcp.json`):

```json
{
  "mcpServers": {
    "batongate-triage": {
      "command": "python",
      "args": ["-m", "src.mcp.server"],
      "cwd": "/path/to/agent-loop",
      "env": { "PYTHONPATH": "/path/to/agent-loop" }
    }
  }
}
```

Use the interpreter from the environment where `requirements-mcp.txt` is installed
(for example `.venv/Scripts/python.exe`). If your client ignores `cwd`, point
`PYTHONPATH` at the repo root as shown.
