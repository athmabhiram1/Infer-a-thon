"""Gate a GitHub PR by link: strict URL parsing, bounded fetch, error shapes, route.

Fail closed. The API URL is built only from validated owner/repo/number, never
from raw input. ``GITHUB_TOKEN`` (optional) is sent only to api.github.com and
is never logged, cached or returned.
"""
from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
from collections import OrderedDict, deque
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.guard.policy import MAX_INPUT_BYTES

router = APIRouter(tags=["github"])

API_HOST = "api.github.com"
API_BASE = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "batongate/1"
DIFF_LIMIT_BYTES = MAX_INPUT_BYTES  # the gate's own max diff size (128 KiB)
MAX_CHANGED_FILES = 300
MAX_CHANGED_LINES = 6000
MAX_URL_CHARS = 300
MAX_REDIRECTS = 2
HTTP_TIMEOUT_S = 15.0
TOTAL_DEADLINE_S = 20.0
TITLE_MAX = 200
AUTHOR_MAX = 100
REF_MAX = 200
CACHE_TTL_S = 300.0
CACHE_MAX = 64
LOCAL_RATE_LIMIT = 20
LOCAL_RATE_WINDOW_S = 60.0

_OWNER_RE = re.compile(r"[A-Za-z0-9-]{1,39}")
_REPO_RE = re.compile(r"[A-Za-z0-9._-]{1,100}")
_SHA_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_WEB_PATH_RE = re.compile(
    r"/(?P<o>[A-Za-z0-9-]{1,39})/(?P<r>[A-Za-z0-9._-]{1,100})/pull/(?P<n>[0-9]{1,10})"
    r"(?:\.(?:diff|patch)|(?:/(?:files|commits|checks))?/?)"
)
_BARE_RE = re.compile(
    r"(?P<o>[A-Za-z0-9-]{1,39})/(?P<r>[A-Za-z0-9._-]{1,100})(?:#|/pull/)(?P<n>[0-9]{1,10})"
)
_HOSTS = {"github.com", "www.github.com"}


class GitHubPRError(Exception):
    """A fetch/parse failure with an HTTP status and a stable error code."""

    def __init__(self, status: int, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, **self.extra}}

    def response(self) -> JSONResponse:
        return JSONResponse(status_code=self.status, content=self.body())


def _invalid(why: str) -> GitHubPRError:
    return GitHubPRError(400, "invalid_url", f"not a valid GitHub pull request link: {why}")


# ---------------------------------------------------------------------------
# URL parsing
# ---------------------------------------------------------------------------

def parse_pr_url(url: Any) -> tuple[str, str, int]:
    """Return ``(owner, repo, number)`` or raise ``GitHubPRError(400, invalid_url)``."""
    if not isinstance(url, str) or not url:
        raise _invalid("empty")
    if len(url) > MAX_URL_CHARS:
        raise _invalid("too long")
    if any(ord(c) > 126 or unicodedata.category(c).startswith("C") or c.isspace() for c in url):
        raise _invalid("whitespace, control or non-ASCII characters")
    if "%" in url or "\\" in url or ".." in url:
        raise _invalid("encoded or traversal characters")
    bare = _BARE_RE.fullmatch(url)
    if bare:
        owner, repo, num = bare.group("o"), bare.group("r"), bare.group("n")
    else:
        try:
            parts = urlsplit(url)
        except ValueError:
            raise _invalid("unparseable") from None
        if parts.scheme != "https":
            raise _invalid("scheme must be https")
        if parts.netloc.lower() not in _HOSTS:  # also rejects userinfo and ports
            raise _invalid("host must be github.com")
        m = _WEB_PATH_RE.fullmatch(parts.path)
        if not m:
            raise _invalid("expected https://github.com/OWNER/REPO/pull/NUMBER")
        owner, repo, num = m.group("o"), m.group("r"), m.group("n")
    number = int(num)
    if not (_OWNER_RE.fullmatch(owner) and _REPO_RE.fullmatch(repo)) or repo in {".", ".."}:
        raise _invalid("bad owner or repository name")
    if not 1 <= number <= 10**9:
        raise _invalid("pull request number out of range")
    return owner, repo, number


def canonical_url(owner: str, repo: str, number: int) -> str:
    return f"https://github.com/{owner}/{repo}/pull/{number}"


# ---------------------------------------------------------------------------
# Cache (in-memory, TTL, bounded)
# ---------------------------------------------------------------------------

_CACHE: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_key(owner: str, repo: str, number: int) -> str:
    return f"{owner}/{repo}/{number}".lower()


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _cache_get(key: str) -> dict | None:
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if item is None:
            return None
        if time.monotonic() - item[0] > CACHE_TTL_S:
            del _CACHE[key]
            return None
        _CACHE.move_to_end(key)
        return item[1]


def _cache_put(key: str, value: dict) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = (time.monotonic(), value)
        _CACHE.move_to_end(key)
        while len(_CACHE) > CACHE_MAX:
            _CACHE.popitem(last=False)


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------

def _clean_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    kept = "".join(c for c in value if not unicodedata.category(c).startswith("C"))
    return kept.strip()[:limit]


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _rate_limit(headers: httpx.Headers) -> dict | None:
    def num(name: str) -> int | None:
        try:
            return int(headers.get(name, ""))
        except (TypeError, ValueError):
            return None
    limit, remaining, reset = num("x-ratelimit-limit"), num("x-ratelimit-remaining"), num("x-ratelimit-reset")
    if limit is None and remaining is None and reset is None:
        return None
    return {"limit": limit, "remaining": remaining, "reset_epoch": reset}


def _send(client: httpx.Client, url: str, accept: str, token: str | None, deadline: float):
    """GET with manual same-host redirects (max 2). Returns an open streaming response."""
    headers = {"Accept": accept, "User-Agent": USER_AGENT, "X-GitHub-Api-Version": API_VERSION}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for _ in range(MAX_REDIRECTS + 1):
        if time.monotonic() > deadline:
            raise GitHubPRError(504, "timeout", "GitHub did not answer in time")
        resp = client.send(client.build_request("GET", url, headers=headers), stream=True,
                           follow_redirects=False)
        if resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location", "")
            resp.close()
            try:
                target = urlsplit(location)
            except ValueError:
                target = None
            if (target is None or target.scheme != "https" or target.netloc.lower() != API_HOST
                    or target.username or target.port):
                raise GitHubPRError(502, "github_error", "GitHub redirected to an unexpected location")
            url = f"{API_BASE}{target.path}" + (f"?{target.query}" if target.query else "")
            continue
        return resp
    raise GitHubPRError(502, "github_error", "too many redirects from GitHub")


def _fail_status(resp: httpx.Response, token: bool) -> GitHubPRError:
    code = resp.status_code
    rate = _rate_limit(resp.headers)
    exhausted = rate is not None and rate.get("remaining") == 0
    if code in (403, 429) and (exhausted or code == 429 or "retry-after" in resp.headers):
        reset = rate.get("reset_epoch") if rate else None
        hint = ("Wait for the reset time." if token else
                "Set GITHUB_TOKEN to raise the limit from 60 to 5,000 requests per hour.")
        return GitHubPRError(429, "rate_limited", f"GitHub API rate limit reached. {hint}",
                             reset_epoch=reset, token_configured=token)
    if code == 404:
        return GitHubPRError(404, "not_found",
                             "Pull request not found. It may not exist, or the repository is private "
                             "and needs a GITHUB_TOKEN with read access.")
    if code in (401, 403):
        return GitHubPRError(502, "github_error", f"GitHub refused the request (HTTP {code}); check GITHUB_TOKEN permissions.")
    return GitHubPRError(502, "github_error", f"GitHub returned HTTP {code}")


def _guard_http(call):
    try:
        return call()
    except GitHubPRError:
        raise
    except httpx.TimeoutException:
        raise GitHubPRError(504, "timeout", "GitHub did not answer in time") from None
    except httpx.HTTPError:
        raise GitHubPRError(502, "github_error", "could not reach GitHub") from None


def _metadata(client: httpx.Client, url: str, token: str | None, deadline: float) -> tuple[dict, dict | None]:
    resp = _send(client, url, "application/vnd.github+json", token, deadline)
    try:
        if resp.status_code != 200:
            resp.read()
            raise _fail_status(resp, bool(token))
        body = b""
        for chunk in resp.iter_bytes():
            body += chunk
            if len(body) > 2_000_000:
                raise GitHubPRError(502, "github_error", "metadata response too large")
            if time.monotonic() > deadline:
                raise GitHubPRError(504, "timeout", "GitHub did not answer in time")
        rate = _rate_limit(resp.headers)
    finally:
        resp.close()
    import json
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise GitHubPRError(502, "github_error", "GitHub returned malformed metadata") from None
    if not isinstance(data, dict):
        raise GitHubPRError(502, "github_error", "GitHub returned malformed metadata")
    return data, rate


def _shape(owner: str, repo: str, number: int, data: dict) -> tuple[dict, dict]:
    head = data.get("head") if isinstance(data.get("head"), dict) else {}
    base = data.get("base") if isinstance(data.get("base"), dict) else {}
    user = data.get("user") if isinstance(data.get("user"), dict) else {}
    sha = head.get("sha")
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        raise GitHubPRError(502, "github_error", "GitHub metadata has no valid head commit")
    state = data.get("state")
    if data.get("merged") is True:
        state = "merged"
    elif state not in ("open", "closed"):
        raise GitHubPRError(502, "github_error", "GitHub metadata has an unknown state")
    source = {
        "type": "github_pr", "url": canonical_url(owner, repo, number),
        "owner": owner, "repo": repo, "number": number, "head_sha": sha,
        "base_ref": _clean_text(base.get("ref"), REF_MAX), "head_ref": _clean_text(head.get("ref"), REF_MAX),
    }
    def stamp(key: str) -> str | None:
        v = data.get(key)
        return v[:40] if isinstance(v, str) else None
    pr = {
        "title": _clean_text(data.get("title"), TITLE_MAX), "author": _clean_text(user.get("login"), AUTHOR_MAX),
        "state": state, "draft": data.get("draft") is True,
        "additions": _int(data.get("additions")), "deletions": _int(data.get("deletions")),
        "changed_files": _int(data.get("changed_files")), "commits": _int(data.get("commits")),
        "created_at": stamp("created_at"), "merged_at": stamp("merged_at"),
    }
    return source, pr


def _too_large(diff_bytes: int | None, pr: dict) -> GitHubPRError:
    return GitHubPRError(
        413, "too_large",
        f"Diff exceeds the gate limit ({DIFF_LIMIT_BYTES} bytes). Gate a smaller pull request.",
        diff_bytes=diff_bytes, limit_bytes=DIFF_LIMIT_BYTES, changed_files=pr["changed_files"],
        additions=pr["additions"], deletions=pr["deletions"])


def _download_diff(client: httpx.Client, url: str, token: str | None, deadline: float, pr: dict) -> tuple[str, dict | None]:
    resp = _send(client, url, "application/vnd.github.diff", token, deadline)
    try:
        if resp.status_code in (406, 422):
            resp.read()
            raise _too_large(None, pr)
        if resp.status_code != 200:
            resp.read()
            raise _fail_status(resp, bool(token))
        buf = bytearray()
        for chunk in resp.iter_bytes():
            buf += chunk
            if len(buf) > DIFF_LIMIT_BYTES:
                raise _too_large(None, pr)
            if time.monotonic() > deadline:
                raise GitHubPRError(504, "timeout", "GitHub did not answer in time")
        rate = _rate_limit(resp.headers)
    finally:
        resp.close()
    try:
        text = bytes(buf).decode("utf-8")
    except UnicodeDecodeError:
        raise GitHubPRError(502, "bad_diff", "diff is not valid UTF-8") from None
    if "diff --git " not in text and not re.search(r"^--- ", text, re.M):
        raise GitHubPRError(502, "bad_diff", "GitHub response is not a unified diff")
    return text, rate


def fetch_pr(owner: str, repo: str, number: int, token: str | None = None,
             *, transport: httpx.BaseTransport | None = None) -> dict:
    """Fetch PR metadata and unified diff. Raises ``GitHubPRError``; never returns the token."""
    if token is None:
        token = os.environ.get("GITHUB_TOKEN", "").strip() or None
    key = _cache_key(owner, repo, number)
    hit = _cache_get(key)
    if hit is not None:
        return {**hit, "cached": True}
    api_url = f"{API_BASE}/repos/{owner}/{repo}/pulls/{number}"
    deadline = time.monotonic() + TOTAL_DEADLINE_S

    def run() -> dict:
        with httpx.Client(timeout=HTTP_TIMEOUT_S, follow_redirects=False, transport=transport) as client:
            data, rate = _metadata(client, api_url, token, deadline)
            source, pr = _shape(owner, repo, number, data)
            files, adds, dels = pr["changed_files"], pr["additions"] or 0, pr["deletions"] or 0
            if (files or 0) > MAX_CHANGED_FILES or adds + dels > MAX_CHANGED_LINES:
                raise _too_large(None, pr)
            diff, rate2 = _download_diff(client, api_url, token, deadline, pr)
            return {"source": source, "pr": pr, "diff": diff,
                    "diff_bytes": len(diff.encode("utf-8")), "cached": False,
                    "rate_limit": rate2 or rate}

    result = _guard_http(run)
    _cache_put(key, result)
    return dict(result)


# ---------------------------------------------------------------------------
# Local per-client rate limit
# ---------------------------------------------------------------------------

class _Limiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def allow(self, client: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 1024:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < LOCAL_RATE_WINDOW_S}
            q = self._hits.setdefault(client, deque())
            while q and now - q[0] >= LOCAL_RATE_WINDOW_S:
                q.popleft()
            if len(q) >= LOCAL_RATE_LIMIT:
                return False
            q.append(now)
            return True


LIMITER = _Limiter()


def check_local_rate(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    if not LIMITER.allow(host):
        raise GitHubPRError(429, "local_rate_limited",
                            f"Too many requests; limit is {LOCAL_RATE_LIMIT} per minute.",
                            retry_after_seconds=int(LOCAL_RATE_WINDOW_S))


def fetch_for_url(url: str) -> dict:
    owner, repo, number = parse_pr_url(url)
    return fetch_pr(owner, repo, number)


def ledger_source(source: dict | None) -> dict | None:
    """The only source fields written to the ledger (no diff, no token)."""
    if not isinstance(source, dict):
        return None
    return {k: source.get(k) for k in ("type", "url", "owner", "repo", "number", "head_sha")}


class PRRequest(BaseModel):
    url: str = Field(min_length=1, max_length=5000)


@router.post("/v1/github/pr")
def github_pr(req: PRRequest, request: Request):
    try:
        check_local_rate(request)
        return fetch_for_url(req.url)
    except GitHubPRError as exc:
        return exc.response()
