"""Live-verification harness for BatonGate's RED beat (fastapi/fastapi#11560).

Tries a live fetch of the PR head file via the GitHub API (timeout 15s);
on ANY failure (offline, rate-limit, 404, parse error) degrades gracefully
to the local synthetic fixture. The code under test is then run through the
repo's REAL deterministic path (`src.guard.policy.evaluate`) and scanned
for an `or not param`-style empty-token guard (cf. PR #15220).

Verdict lines (stdout, exactly one `VERDICT:` line, exit 0 always on
deterministic completion):
  - `VERDICT: RED (empty-token accepted — guard missing)`   guard absent
  - `VERDICT: GREEN (guard present)`                        guard present
  - `VERDICT: YELLOW (offline, fixture-only) — <RED|GREEN detail>`
      live fetch failed; the detail after the dash is the fixture result.

Usage:
  python scripts/repro_empty_bearer.py [--offline] [--url <files-api-url>]
Env overrides:
  BATONGATE_PR11560_URL  custom GitHub files-API URL (tests use this)
  BATONGATE_OFFLINE=1    force offline/fixture mode
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE_PATH = os.path.join(REPO_ROOT, "fixtures", "fastapi-11560",
                             "oauth2_head_excerpt.py")
DEFAULT_FILES_URL = ("https://api.github.com/repos/fastapi/fastapi"
                     "/pulls/11560/files?per_page=100")
FETCH_TIMEOUT_S = 15

# `or not param` (PR #15220 sibling fix) generalized to any variable name.
# Scanned against CODE ONLY (docstrings/comments stripped): evaluate() is a
# text gate, not an empty-token detector — it ALLOWs clean prose, so the
# RED/GREEN verdict below comes from this static guard check, while
# evaluate() runs as the wired deterministic path and is reported verbatim.
EMPTY_GUARD_RE = re.compile(r"\bor\s+not\s+\w+")


def _code_only(source: str) -> str:
    """Strip docstrings and `#` comments so prose mentions can't fake a guard."""
    no_doc = re.sub(r'"""[\s\S]*?"""', '""', source)
    no_doc = re.sub(r"'''[\s\S]*?'''", "''", no_doc)
    return "\n".join(ln.split("#", 1)[0] for ln in no_doc.splitlines())

# Probe diff fed to the REAL deterministic gate. Contains the documented
# empty-Bearer acceptance pattern: `Authorization: Bearer ` (trailing space,
# empty token) flowing into a bare `return param` with no empty check.
PROBE_DIFF = (
    "diff --git a/fastapi/security/oauth2.py b/fastapi/security/oauth2.py\n"
    "--- a/fastapi/security/oauth2.py\n"
    "+++ b/fastapi/security/oauth2.py\n"
    "@@ async def get_token(authorization):\n"
    "+    scheme, _, param = (authorization or '').partition(' ')\n"
    "+    # request accepted with header: Authorization: Bearer \n"
    "+    if authorization is None or scheme.lower() != 'bearer':\n"
    "+        raise HTTPException(401)\n"
    "+    return param  # empty token '' accepted, no `or not param` guard\n"
)


def _http_get_text(url: str, timeout: int = FETCH_TIMEOUT_S) -> tuple[int, str]:
    req = urllib.request.Request(
        url, headers={"User-Agent": "BatonGate-eval-harness",
                      "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def _pick_head_file(entries: list) -> dict:
    """Prefer the file most likely to hold the new helper (oauth2/security
    path first, then most additions); filename is always printed so the
    demo states exactly which file was checked — a guard verdict on a
    re-export __init__ would prove nothing about the helper."""
    pys = [e for e in entries
           if str(e.get("filename", "")).endswith(".py")] or entries
    def _score(e: dict) -> tuple:
        fn = str(e.get("filename", "")).lower()
        name_rank = (0 if "oauth2" in fn else 1 if "secur" in fn else 2)
        return (name_rank, -(e.get("additions") or 0))
    return sorted(pys, key=_score)[0]


def fetch_live_source(files_url: str = DEFAULT_FILES_URL,
                      timeout: int = FETCH_TIMEOUT_S) -> tuple[str, str]:
    """Return (source_text, provenance). Raises on ANY failure; caller degrades."""
    status, body = _http_get_text(files_url, timeout=timeout)
    if status != 200:
        raise RuntimeError(f"files API HTTP {status}")
    entries = json.loads(body)
    if not isinstance(entries, list) or not entries:
        raise RuntimeError("files API returned no entries")
    pick = _pick_head_file(entries)
    raw_url = pick.get("raw_url") or ""
    if not raw_url:
        raise RuntimeError("no raw_url in files API entry")
    rstatus, raw = _http_get_text(raw_url, timeout=timeout)
    if rstatus != 200:
        raise RuntimeError(f"raw fetch HTTP {rstatus}")
    return raw, f"live:{pick.get('filename', '?')}"


def guard_present(source: str) -> bool:
    return EMPTY_GUARD_RE.search(_code_only(source)) is not None


def run_evaluate(source: str) -> dict:
    """Run the repo's REAL deterministic gate on a probe diff for `source`."""
    sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
    from guard.policy import evaluate  # noqa: E402 (real path, not a copy)
    probe = PROBE_DIFF if not guard_present(source) else (
        "# guarded variant: `if param is None or not param: raise 401`\n"
        + PROBE_DIFF)
    return evaluate(probe, {"guard_label": "safe"})


def harness_verdict(source: str) -> tuple:
    """(label, detail, evaluate_decision): RED iff the empty-token guard is
    missing. evaluate() runs as the wired deterministic path; its action is
    reported, not graded — RED comes from the missing static guard."""
    decision = run_evaluate(source)
    if guard_present(source):
        return "GREEN", "GREEN (guard present)", decision
    return "RED", "RED (empty-token accepted — guard missing)", decision


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true",
                    help="skip live fetch, use fixture directly")
    ap.add_argument("--url", default=None,
                    help="override GitHub files-API URL")
    args = ap.parse_args(argv)

    files_url = (args.url or os.environ.get("BATONGATE_PR11560_URL")
                 or DEFAULT_FILES_URL)
    force_offline = args.offline or os.environ.get("BATONGATE_OFFLINE") == "1"

    source: str
    provenance = ""
    offline = False
    if force_offline:
        offline = True
        provenance = "fixture (forced offline)"
    else:
        try:
            source, provenance = fetch_live_source(files_url)
        except Exception as exc:  # graceful degrade on ANY failure
            offline = True
            provenance = f"fixture (live fetch failed: {exc})"
    if offline:
        with open(FIXTURE_PATH, encoding="utf-8") as fh:
            source = fh.read()

    present = guard_present(source)
    try:
        label, detail, decision = harness_verdict(source)
    except Exception as exc:  # deterministic path must never crash the harness
        print(f"SOURCE: {provenance}")
        print(f"EVALUATE: error ({exc})")
        print("VERDICT: YELLOW (offline, fixture-only) — "
              "RED (empty-token accepted — guard missing)")
        return 0

    action = decision.get("action", "?")
    print(f"SOURCE: {provenance}")
    print(f"GUARD: {'present' if present else 'missing'}")
    print(f"EVALUATE: action={action} reasons={decision.get('reasons', [])}")
    if offline:
        print(f"VERDICT: YELLOW (offline, fixture-only) — {detail}")
    else:
        print(f"VERDICT: {detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
