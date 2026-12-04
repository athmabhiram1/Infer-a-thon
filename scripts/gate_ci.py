"""Submit a diff to BatonGate and map its verdict to a CI exit code."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_ENDPOINT = "http://localhost:8000/gate"
EXIT_CODES = {"GREEN": 0, "RED": 1, "YELLOW": 2}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", help="BatonGate /gate URL")
    parser.add_argument("diff_file", nargs="?", default="-", help="Diff file, or - for stdin")
    return parser.parse_args()


def read_diff(diff_file: str) -> str:
    if diff_file == "-":
        return sys.stdin.read()
    return Path(diff_file).read_text(encoding="utf-8")


def request_verdict(endpoint: str, diff: str) -> tuple[str, str]:
    payload = json.dumps({"diff": diff}).encode("utf-8")
    request = Request(endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        body = response.read()
    result = json.loads(body)
    if not isinstance(result, dict):
        raise ValueError("response must be a JSON object")
    verdict = result.get("verdict")
    evidence_id = result.get("evidence_id")
    if not isinstance(verdict, str) or verdict not in EXIT_CODES:
        raise ValueError("response has an unexpected verdict")
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ValueError("response has an unexpected verdict or missing evidence ID")
    return verdict, evidence_id


def main() -> int:
    args = parse_args()
    endpoint = args.endpoint or os.environ.get("BATONGATE_URL") or DEFAULT_ENDPOINT
    try:
        diff = read_diff(args.diff_file)
    except (OSError, UnicodeError):
        print("Could not read diff input", file=sys.stderr)
        return 5

    try:
        verdict, evidence_id = request_verdict(endpoint, diff)
    except HTTPError:
        print("BatonGate returned an HTTP error", file=sys.stderr)
        return 4
    except (URLError, TimeoutError, OSError):
        print("Could not connect to BatonGate", file=sys.stderr)
        return 5
    except (ValueError, json.JSONDecodeError):
        print("BatonGate returned a malformed response", file=sys.stderr)
        return 3

    print(f"{verdict} {evidence_id}")
    return EXIT_CODES[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
