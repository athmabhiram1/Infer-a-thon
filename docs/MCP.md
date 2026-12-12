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

Primary setup: the legacy flat entry. Add the `batongate` object inside the
existing `"mcp": { ... }` object of your opencode config (global
`~/.config/opencode/opencode.jsonc`, or a project `opencode.json`), next to the
servers already there. Use absolute paths, the Python that has
`requirements-mcp.txt` installed, and the checkout of this branch:

```jsonc
"mcp": {
  // ...your other servers stay as they are...
  "batongate": {
    "type": "local",
    "command": [
      "C:\\path\\to\\venv\\Scripts\\python.exe",
      "-m",
      "src.mcp.server"
    ],
    "cwd": "C:\\path\\to\\Infer-a-Thon\\.worktrees\\agent-triage",
    "environment": {
      "PYTHONPATH": "C:\\path\\to\\Infer-a-Thon\\.worktrees\\agent-triage"
    },
    "enabled": true
  }
}
```

In a plain checkout of the branch, drop the `\\.worktrees\\agent-triage` suffix.
This is the entry used for the 2026-12-12 live checks below. `cwd` and
`PYTHONPATH` both point at the repo; either one alone is enough for the server to
start (`-m src.mcp.server` resolves from either), and the server finds
`rules.yaml`, the leak corpus and the `.env` key from its own package location.
Set `"enabled": false` to switch the server off.

> **Warning: do not run `opencode mcp list` or `opencode mcp add` against a
> global config.** In opencode 2.4.5 both rewrite a legacy config into the
> `mcp.servers` form and drop entries that only have `enabled`. Observed on
> 2026-12-12: the `grep_app` and `websearch` entries were removed from the
> user's global config. Back the config up before any `opencode mcp ...`
> command, and do not use those commands to check BatonGate. Verify instead by
> starting opencode and looking in `~/.local/share/opencode/log/opencode.log`
> for the line `mcp connected server=batongate tools=6`, or by asking opencode
> to list BatonGate's tools. To prove the server itself works without opencode,
> use the next section.

## Verify without opencode

Run from the repo root with the venv Python that has `requirements-mcp.txt`
installed. It starts the real stdio server the way opencode does, lists the tools
and calls one local tool (no key, no network; about 5 seconds):

```powershell
@'
import asyncio, json, os, sys
from mcp import Client, StdioServerParameters
here = os.getcwd()
p = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp.server"], cwd=here,
                          env={**os.environ, "PYTHONPATH": here})
async def main():
    async with Client(p) as c:
        print("tools:", [t.name for t in (await c.list_tools()).tools])
        diff = open("fixtures/prs/fastapi-11560-risky.diff", encoding="utf-8").read()
        r = await c.call_tool("changed_files", {"diff": diff})
        print("changed_files count:", json.loads(r.content[0].text)["count"])
asyncio.run(main())
'@ | C:\path\to\venv\Scripts\python.exe -
```

Expected: `tools:` with the six names (`changed_files`, `classify_paths`,
`blast_radius`, `map_tests`, `guard_diff`, `leak_score`) and
`changed_files count: 6`. Checked on 2026-12-12 with the demo venv Python (5.6 s).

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

The `cwd`-only legacy variant logged the same line. On that machine
`opencode mcp list` printed `No MCP servers configured` for every variant, so it
is not a usable check, and it is unsafe for a global config (see the warning
above). Servers connect when a session starts. To check the connection, start a
session and look for the `mcp connected` log line, or ask the agent to call
`changed_files`.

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

The tools take the diff as text, not a path, so each prompt tells the agent to
read the file and pass its content. The outputs below were observed on 2026-12-12
in a real stdio session started with the command of the opencode entry above.

1. "Read `fixtures/prs/fastapi-11560-risky.diff` and pass its full text to
   batongate `changed_files` and `classify_paths`. What kind of change is it?"
   Expected: 6 files; `classify_paths` counts `docs` 1, `auth` 2
   (`fastapi/security/__init__.py`, `fastapi/security/oauth2.py`), `tests` 3. Both
   tools report `credits_debited: 0` and no model.
2. "Run batongate `guard_diff` on the same diff. Which PII label names did it
   find, what is the action, and what did it cost?"
   Expected: `guard_label` safe, `pii_labels` `["phone number"]`, action
   `redact_and_pass`, 5 calls (4 `pii_ner` on `fastino/gliner2-large-v1`, 1
   `guard_qwen` on `Qwen/Qwen3Guard-Gen-4B`), 17 credits, `cost_estimate` about
   $0.00017145, basis `list_price_equivalent`. The diff text is not echoed.
3. "In `evals/leak/paraphrase_cases.jsonl`, take the `diff` field of the line with
   id `PARA-001-ratelimit` and run batongate `leak_score` on it. Then do the same
   for `CTRL-001-moving-average`."
   Expected: `PARA-001-ratelimit` is `contaminated`, score 0.966882, nearest
   `SYN-001`, reason `semantic_near_duplicate`; `CTRL-001-moving-average` is
   `clean`, score 0.562682, nearest `SYN-003`. Each is one `embed` call on
   `BAAI/bge-m3`, 2 credits, about $0.0000178 and $0.0000158.

## Other clients

- Kiro (`.kiro/settings/mcp.json`):
  `{"mcpServers": {"batongate": {"command": "/path/to/python", "args": ["-m", "src.mcp.server"], "cwd": "/path/to/repo", "env": {"PYTHONPATH": "/path/to/repo"}}}}`
- Claude Code (run in the repo root):
  `claude mcp add batongate --env PYTHONPATH=/path/to/repo -- /path/to/python -m src.mcp.server`
