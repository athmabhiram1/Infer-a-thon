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

This server lives only on branch `feature/agent-triage`. That branch is not merged
into `main`; `main` is the submitted version.

Metering is the same as the gate's. Local tools report `credits_debited: 0`, no
calls and no model. SIE tools return the sanitized per-request receipts SIE sent
back, each stamped with the call site's `model` and `role` (the same roles as
`metering.calls[]` on `/gate`); `credits_debited` is their sum, or `null` if any
receipt lacked a credit figure. `cost_estimate` is the gate's labelled list-price
estimate (`src/gate/pricing.py`, `basis: list_price_equivalent`), never a billed
amount; calls without token usage or with an unlisted model are counted in
`unpriced_calls`, never as zero. If a decision is made locally before any SIE
request (a secret in `guard_diff`, a verbatim match in `leak_score`), metering
shows zero receipts, no `cost_estimate`, and says so.

Example (live SIE, 2026-12-12, real stdio session; `guard_diff` on
`fixtures/prs/fastapi-11560-risky.diff`, `leak_score` on the `PARA-001-ratelimit`
diff from `evals/leak/paraphrase_cases.jsonl`; three of the four identical
`pii_ner` chunk receipts are elided):

```json
{"guard_diff": {"guard_label": "safe", "pii_labels": ["phone number"],
  "action": "redact_and_pass", "reasons": ["pii_redacted"],
  "models": ["fastino/gliner2-large-v1", "Qwen/Qwen3Guard-Gen-4B"],
  "metering": {"receipts": 5, "credits_debited": 17, "calls": [
     {"model": "fastino/gliner2-large-v1", "role": "pii_ner", "served_by": "local",
      "usage": {"input_tokens": 0}, "credits_debited": 0},
     {"model": "Qwen/Qwen3Guard-Gen-4B", "role": "guard_qwen", "served_by": "local",
      "usage": {"input_tokens": 3309, "output_tokens": 8, "credits_charged": 17},
      "credits_debited": 17}],
    "cost_estimate": {"usd": 0.00017145, "basis": "list_price_equivalent",
      "source": "https://superlinked.com/models", "as_of": "2026-12-03",
      "priced_calls": 5, "unpriced_calls": 0},
    "note": "credits as reported by SIE per request"}},
 "leak_score": {"leak_score": 0.966882, "verdict": "contaminated", "threshold": 0.92,
  "nearest_corpus_id": "SYN-001", "verbatim_hits": 0, "reason": "semantic_near_duplicate",
  "metering": {"receipts": 1, "credits_debited": 2, "calls": [
     {"model": "BAAI/bge-m3", "role": "embed", "served_by": "local",
      "usage": {"input_tokens": 473, "credits_charged": 2}, "credits_debited": 2}],
    "cost_estimate": {"usd": 1.783e-05, "basis": "list_price_equivalent",
      "source": "https://superlinked.com/models", "as_of": "2026-12-03",
      "priced_calls": 1, "unpriced_calls": 0},
    "note": "credits as reported by SIE per request"}}}
```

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

The `mcp` package is optional. It is not in `requirements.txt`; it lives in
`requirements-mcp.txt` (`mcp==2.3.0`).

```powershell
pip install -r requirements.txt -r requirements-mcp.txt   # mcp==2.3.0, Python 3.10+
python -m src.mcp.server                                  # run from the repo root; stdio
```

Without the `mcp` package the command prints an install hint and exits with code 2.

Test counts: the full suite on this branch needs both files installed
(`pip install -r requirements.txt -r requirements-mcp.txt`). With them,
`python -m pytest -q` gave 918 passed, 3 skipped before merging `demo/main-polish`
and 954 passed, 3 skipped after it (2026-12-12). Without `mcp` the MCP session
tests skip instead of failing, so the passed count is lower.

Docker (not started by `docker compose up`; passes `SIE_API_KEY`/`SIE_BASE_URL`
through from your shell):

```powershell
docker compose --profile mcp run --rm -T mcp
```

## opencode

Keep the opencode config file off screen when recording or presenting. A global
`opencode.jsonc` usually holds other servers' tokens and keys; judges and viewers
should not see it.

Primary form: the legacy flat entry directly inside `mcp`, as used in a global
`~/.config/opencode/opencode.jsonc` (or a project `opencode.json`). Use absolute
paths and the Python that has `requirements-mcp.txt` installed:

```jsonc
{
  "mcp": {
    "batongate": {
      "type": "local",
      "command": ["C:/path/to/venv/Scripts/python.exe", "-m", "src.mcp.server"],
      "environment": { "PYTHONPATH": "C:/path/to/repo" },
      "enabled": true
    }
  }
}
```

`PYTHONPATH` alone is enough: the server finds `rules.yaml`, the leak corpus and
the `.env` key from its own package location, not from the working directory.
`cwd` is optional. opencode 2.4.5 accepts it in the legacy form and honours it: a
legacy entry with `"cwd": "C:/path/to/repo"` and no `PYTHONPATH` also connected
(`-m src.mcp.server` only resolves when the process starts in the repo). Use one
or the other; the example above uses `PYTHONPATH`. Set `"enabled": false` to
switch the server off.

opencode 2.x also has a newer form with servers under `mcp.servers` (it uses
`"disabled": true` instead of `"enabled": false`). opencode 2.4.5 reads both;
`opencode debug config` shows a legacy entry normalised into `mcp.servers`:

```json
{ "mcp": { "servers": { "batongate": {
  "type": "local",
  "command": ["C:/path/to/venv/Scripts/python.exe", "-m", "src.mcp.server"],
  "environment": { "PYTHONPATH": "C:/path/to/repo" } } } } }
```

An earlier note on this branch recorded that with the default protocol `auto`
the handshake once failed ("connection is serving the 2026-07-28 protocol... Set
\"protocol\" for this server") and that `"protocol": "2026-07-28"` fixed it. In
the 2026-12-12 tests below the legacy entry connected without `protocol`; add it
if you see that error.

Tested on 2026-12-12 with opencode 2.4.5, a temp project `opencode.json` holding
only the legacy entry above (venv Python, `PYTHONPATH` set to the worktree), and
`OPENCODE_CONFIG_DIR`/`XDG_CONFIG_HOME` pointed at an empty folder so the global
config was not loaded. `opencode run --standalone --print-logs` logged:

```
message="mcp connected" server=batongate tools=6 ... directory="...\lane_f\oc_legacy"
```

The `cwd`-only legacy variant logged the same line. `opencode mcp list` was not a
useful check on that machine: it printed `No MCP servers configured` for every
variant (legacy, `mcp.servers`, and a config written by `opencode mcp add`), and
also against the background service with the full global config, whose other
servers were not listed either. Servers seem to connect when a session starts,
not when `mcp list` runs. To check the connection, start a session and look for
the `mcp connected` log line, or ask the agent to call `changed_files`.

## Verify in 30 seconds

```powershell
python -m pytest -q tests/test_mcp_server.py tests/test_mcp_sie_tools.py
python -c "from src.mcp.server import changed_files as f; print(f(open('fixtures/prs/fastapi-16802-clean.diff', encoding='utf-8').read())['count'])"
opencode run --standalone --print-logs --log-level debug "Reply with the single word ok" 2>&1 | Select-String "mcp connected"   # uses one model turn
```

The tests are offline (fake SIE clients) and include a real stdio round trip.
The second line runs a local tool with no key and no network. The third starts one
opencode session (one model turn with your configured provider) and shows the
connection line.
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
