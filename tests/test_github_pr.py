"""Gate a GitHub PR by link. No real network: httpx MockTransport and injected fetchers."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import src.api.github_pr as gp
import src.api.main as api
import src.api.read_routes as read_routes
import src.gate.router as router
import src.ledger.worm as worm
from src.api.github_pr import GitHubPRError, fetch_pr, parse_pr_url
from src.api.readiness import write_prewarm_receipt

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
SECRET_TOKEN = "ghp_SUPERSECRETTOKENVALUE0123456789abcd"
DIFF = (
    "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n"
    "@@ -1 +1 @@\n-old\n+new\n"
)


# ------------------------------------------------------------------ URL parser

ACCEPT = [
    ("https://github.com/fastapi/fastapi/pull/16802", ("fastapi", "fastapi", 16802)),
    ("https://www.github.com/o/r/pull/1", ("o", "r", 1)),
    ("https://github.com/o/r/pull/7/", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7/files", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7/commits", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7/checks", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7.diff", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7.patch", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7?diff=split", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7#issuecomment-1", ("o", "r", 7)),
    ("https://github.com/o/r/pull/7/files?w=1#diff-abc", ("o", "r", 7)),
    ("HTTPS://GitHub.com/o/r.js/pull/7", ("o", "r.js", 7)),
    ("o/r#123", ("o", "r", 123)),
    ("o/r/pull/123", ("o", "r", 123)),
    ("https://github.com/o/r/pull/1000000000", ("o", "r", 10**9)),
]
REJECT = [
    "", "   ", None, 5,
    "https://github.com.evil.com/o/r/pull/1",
    "https://evil.com/github.com/o/r/pull/1",
    "https://evil.com/o/r/pull/1",
    "https://api.github.com/repos/o/r/pulls/1",
    "https://user:pw@github.com/o/r/pull/1",
    "https://github.com@evil.com/o/r/pull/1",
    "https://github.com:8443/o/r/pull/1",
    "https://github.com:443/o/r/pull/1",
    "http://github.com/o/r/pull/1",
    "javascript:alert(1)",
    "file:///etc/passwd",
    "ftp://github.com/o/r/pull/1",
    "//github.com/o/r/pull/1",
    "https://127.0.0.1/o/r/pull/1",
    "https://[::1]/o/r/pull/1",
    "https://140.82.112.3/o/r/pull/1",
    "https://github.com/o/r/pull/0",
    "https://github.com/o/r/pull/1000000001",
    "https://github.com/o/r/pull/-1",
    "https://github.com/o/r/pull/abc",
    "https://github.com/o/r/issues/1",
    "https://github.com/o/r/pull/1/other",
    "https://github.com/o/../pull/1",
    "https://github.com/../r/pull/1",
    "https://github.com/o/r/../pull/1",
    "https://github.com/o/r%2Fx/pull/1",
    "https://github.com/o%2fx/r/pull/1",
    "https://github.com/o/r/pull/1%0d%0a",
    "https://github.com/o/r/pull/1 ",
    " https://github.com/o/r/pull/1",
    "https://github.com/o/r/pull/1\n",
    "https://github.com/o/r/pull/1\x00",
    "https://github.com/o/r\\x/pull/1",
    "https://github.com/" + "a" * 40 + "/r/pull/1",
    "https://github.com/o/" + "r" * 101 + "/pull/1",
    "https://github.com/o/r/pull/1?" + "a" * 300,
    "o/r#0",
    "o/../r#1",
    "https://github.com/o_x/r/pull/1",
    "https://github.com/\u043e/r/pull/1",
]


@pytest.mark.parametrize("url,expected", ACCEPT)
def test_parse_accepts(url, expected):
    assert parse_pr_url(url) == expected


@pytest.mark.parametrize("url", REJECT)
def test_parse_rejects(url):
    with pytest.raises(GitHubPRError) as err:
        parse_pr_url(url)
    assert err.value.status == 400 and err.value.code == "invalid_url"


def test_url_over_300_chars_rejected():
    with pytest.raises(GitHubPRError):
        parse_pr_url("https://github.com/o/r/pull/1#" + "a" * 280)


# ----------------------------------------------------------------- fixtures

@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    gp.clear_cache()
    gp.LIMITER.reset()
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    original_append = worm.append
    ledger = tmp_path / "a.jsonl"
    monkeypatch.setattr(worm, "append", lambda _p, entry: original_append(str(ledger), entry))
    monkeypatch.setattr(read_routes, "LEDGER_PATH", str(ledger))
    receipt = tmp_path / "prewarm.json"
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", receipt)
    write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                          models=tuple(api._PREWARM_MODELS), warm_ms=1)
    monkeypatch.setattr(api, "_METRICS", False)
    monkeypatch.setattr(api, "sie_guard", lambda _d: {"label": "safe"})
    monkeypatch.setattr(api, "sie_leak", lambda _t: {"verdict": "clean", "metering": []})
    monkeypatch.setattr(api, "sie_narrate", lambda *_a: {"text": None, "error": "offline"})
    monkeypatch.setattr(api, "sie_decide", lambda _s: {"decision": None, "error": "offline"})
    monkeypatch.setattr(
        router, "rerank_hint",
        lambda q, c, rules: {**router.exemplar_hint(q, list(c), path="NUL"), "metering": []})
    api.clear_recent()
    yield ledger
    gp.clear_cache()
    gp.LIMITER.reset()
    api.clear_recent()


def meta(**over):
    data = {
        "title": "Fix the thing", "state": "open", "merged": False, "draft": False,
        "user": {"login": "octocat"}, "additions": 1, "deletions": 1, "changed_files": 1,
        "commits": 1, "created_at": "2026-01-01T00:00:00Z", "merged_at": None,
        "head": {"sha": SHA, "ref": "feature"}, "base": {"ref": "main"},
    }
    data.update(over)
    return data


RATE = {"x-ratelimit-limit": "60", "x-ratelimit-remaining": "58", "x-ratelimit-reset": "1800000000"}


def transport(meta_resp=None, diff_resp=None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        accept = request.headers.get("accept", "")
        if "diff" in accept:
            return diff_resp() if callable(diff_resp) else (
                diff_resp or httpx.Response(200, text=DIFF, headers=RATE))
        return meta_resp() if callable(meta_resp) else (
            meta_resp or httpx.Response(200, json=meta(), headers=RATE))
    return httpx.MockTransport(handler)


# -------------------------------------------------------------------- fetch

def test_fetch_success_shape_and_headers():
    seen = []
    res = fetch_pr("o", "r", 5, transport=transport(seen=seen))
    assert res["source"] == {
        "type": "github_pr", "url": "https://github.com/o/r/pull/5", "owner": "o", "repo": "r",
        "number": 5, "head_sha": SHA, "base_ref": "main", "head_ref": "feature"}
    assert res["pr"] == {
        "title": "Fix the thing", "author": "octocat", "state": "open", "draft": False,
        "additions": 1, "deletions": 1, "changed_files": 1, "commits": 1,
        "created_at": "2026-01-01T00:00:00Z", "merged_at": None}
    assert res["diff"] == DIFF and res["diff_bytes"] == len(DIFF.encode()) and res["cached"] is False
    assert res["rate_limit"] == {"limit": 60, "remaining": 58, "reset_epoch": 1800000000}
    assert [str(r.url) for r in seen] == ["https://api.github.com/repos/o/r/pulls/5"] * 2
    assert seen[0].headers["accept"] == "application/vnd.github+json"
    assert seen[1].headers["accept"] == "application/vnd.github.diff"
    for r in seen:
        assert r.headers["user-agent"] == "batongate/1"
        assert r.headers["x-github-api-version"] == "2022-11-28"
        assert "authorization" not in r.headers


def test_fetch_state_merged_and_sanitised_text():
    m = meta(state="closed", merged=True, merged_at="2026-01-02T00:00:00Z",
             title="a\x00b\u202ec\n" + "x" * 500, user={"login": "ev\x1bil"})
    res = fetch_pr("o", "r", 5, transport=transport(
        httpx.Response(200, json=m), diff_resp=httpx.Response(200, text=DIFF)))
    assert res["pr"]["state"] == "merged"
    assert res["pr"]["title"].startswith("abc") and len(res["pr"]["title"]) == 200
    assert "\x00" not in res["pr"]["title"] and "\u202e" not in res["pr"]["title"]
    assert res["pr"]["author"] == "evil"
    assert res["rate_limit"] is None


def test_fetch_404():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(404, json={"message": "Not Found"})))
    assert err.value.status == 404 and err.value.code == "not_found"
    assert "GITHUB_TOKEN" in err.value.message


def test_fetch_rate_limited_403_with_headers():
    h = {"x-ratelimit-limit": "60", "x-ratelimit-remaining": "0", "x-ratelimit-reset": "1800000123"}
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(403, json={}, headers=h)))
    e = err.value
    assert (e.status, e.code) == (429, "rate_limited")
    assert e.extra == {"reset_epoch": 1800000123, "token_configured": False}


def test_fetch_rate_limited_reports_token_configured(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_TOKEN)
    h = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "5"}
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(403, headers=h)))
    assert err.value.extra["token_configured"] is True
    assert SECRET_TOKEN not in json.dumps(err.value.body())


def test_fetch_plain_403_is_github_error():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(403, headers=RATE)))
    assert (err.value.status, err.value.code) == (502, "github_error")


def test_fetch_server_error_is_github_error():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(500)))
    assert (err.value.status, err.value.code) == (502, "github_error")


@pytest.mark.parametrize("status", [406, 422])
def test_fetch_diff_too_large_status(status):
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(diff_resp=httpx.Response(status, json={})))
    e = err.value
    assert (e.status, e.code) == (413, "too_large")
    assert e.extra["limit_bytes"] == 128 * 1024 and e.extra["diff_bytes"] is None
    assert e.extra["changed_files"] == 1 and e.extra["additions"] == 1 and e.extra["deletions"] == 1


@pytest.mark.parametrize("over", [{"changed_files": 301}, {"additions": 6000, "deletions": 1}])
def test_fetch_metadata_too_large_skips_diff_download(over):
    seen = []
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(200, json=meta(**over)), seen=seen))
    assert err.value.status == 413 and len(seen) == 1  # metadata only


def test_fetch_oversized_body_stops_streaming():
    yielded = []

    def body():
        for _ in range(10_000):
            yielded.append(1)
            yield b"x" * 1024

    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(diff_resp=lambda: httpx.Response(200, content=body())))
    assert err.value.status == 413 and err.value.code == "too_large"
    assert len(yielded) <= 130  # stopped right after 128 KiB, not 10 MB


def test_fetch_exactly_limit_is_accepted():
    pad = "+" + "a" * 100 + "\n"
    text = DIFF
    while len(text.encode()) + len(pad) <= gp.DIFF_LIMIT_BYTES:
        text += pad
    res = fetch_pr("o", "r", 5, transport=transport(diff_resp=httpx.Response(200, text=text)))
    assert res["diff_bytes"] <= gp.DIFF_LIMIT_BYTES


def test_fetch_non_diff_body_is_bad_diff():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(diff_resp=httpx.Response(200, text="<html>hi</html>")))
    assert (err.value.status, err.value.code) == (502, "bad_diff")


def test_fetch_empty_body_is_bad_diff():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(diff_resp=httpx.Response(200, content=b"")))
    assert err.value.code == "bad_diff"


def test_fetch_invalid_utf8_is_bad_diff():
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=transport(
            diff_resp=httpx.Response(200, content=b"diff --git a/x b/x\n\xff\xfe\n")))
    assert err.value.code == "bad_diff"


def test_fetch_timeout_maps_to_504():
    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=httpx.MockTransport(boom))
    assert (err.value.status, err.value.code) == (504, "timeout")


def test_fetch_connection_error_maps_to_502():
    def boom(request):
        raise httpx.ConnectError("no", request=request)
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=httpx.MockTransport(boom))
    assert (err.value.status, err.value.code) == (502, "github_error")


def test_fetch_malformed_metadata_fails_closed():
    for bad in (httpx.Response(200, text="not json"), httpx.Response(200, json=[1]),
                httpx.Response(200, json=meta(head={"sha": "zz"})),
                httpx.Response(200, json=meta(state="weird"))):
        gp.clear_cache()
        with pytest.raises(GitHubPRError) as err:
            fetch_pr("o", "r", 5, transport=transport(bad))
        assert err.value.code == "github_error"


def test_redirect_to_other_host_refused():
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://evil.example/steal"})

    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, token=SECRET_TOKEN, transport=httpx.MockTransport(handler))
    assert err.value.code == "github_error"
    assert hosts == ["api.github.com"]  # evil.example was never contacted


def test_redirect_same_host_followed_and_loop_capped():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path.startswith("/repos/"):
            return httpx.Response(301, headers={"location": "https://api.github.com/repositories/9/pulls/5"})
        if "diff" in request.headers.get("accept", ""):
            return httpx.Response(200, text=DIFF)
        return httpx.Response(200, json=meta())

    res = fetch_pr("o", "r", 5, transport=httpx.MockTransport(handler))
    assert res["diff"] == DIFF
    assert any("/repositories/9/pulls/5" in u for u in seen)

    def loop(request):
        return httpx.Response(302, headers={"location": "https://api.github.com/repos/o/r/pulls/5"})

    gp.clear_cache()
    with pytest.raises(GitHubPRError) as err:
        fetch_pr("o", "r", 5, transport=httpx.MockTransport(loop))
    assert err.value.code == "github_error"


def test_token_sent_only_to_api_github_and_never_returned(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_TOKEN)
    seen = []
    res = fetch_pr("o", "r", 5, transport=transport(seen=seen))
    assert seen and all(r.url.host == "api.github.com" for r in seen)
    assert all(r.headers["authorization"] == f"Bearer {SECRET_TOKEN}" for r in seen)
    assert SECRET_TOKEN not in json.dumps(res)
    assert SECRET_TOKEN not in repr(gp._CACHE)


def test_no_authorization_header_without_token():
    seen = []
    fetch_pr("o", "r", 5, transport=transport(seen=seen))
    assert all("authorization" not in r.headers for r in seen)


def test_cache_hit_sets_cached_and_skips_network():
    seen = []
    first = fetch_pr("O", "R", 5, transport=transport(seen=seen))
    n = len(seen)
    second = fetch_pr("o", "r", 5, transport=transport(seen=seen))
    assert first["cached"] is False and second["cached"] is True
    assert len(seen) == n and second["diff"] == first["diff"]
    assert second["source"]["head_sha"] == SHA


def test_cache_ttl_and_bound(monkeypatch):
    fetch_pr("o", "r", 1, transport=transport())
    t = [gp.time.monotonic() + gp.CACHE_TTL_S + 1]
    monkeypatch.setattr(gp.time, "monotonic", lambda: t[0])
    assert gp._cache_get(gp._cache_key("o", "r", 1)) is None
    for i in range(gp.CACHE_MAX + 10):
        gp._cache_put(f"k{i}", {"x": i})
    assert len(gp._CACHE) == gp.CACHE_MAX


def test_errors_are_not_cached():
    with pytest.raises(GitHubPRError):
        fetch_pr("o", "r", 5, transport=transport(httpx.Response(404)))
    assert fetch_pr("o", "r", 5, transport=transport())["cached"] is False


# ------------------------------------------------------------------- routes

def fake_fetch(owner="fastapi", repo="fastapi", number=16802, diff=None):
    diff = DIFF if diff is None else diff
    source = {"type": "github_pr", "url": f"https://github.com/{owner}/{repo}/pull/{number}",
              "owner": owner, "repo": repo, "number": number, "head_sha": SHA,
              "base_ref": "main", "head_ref": "feature"}
    pr = {"title": "t", "author": "a", "state": "open", "draft": False, "additions": 1,
          "deletions": 1, "changed_files": 1, "commits": 1, "created_at": None, "merged_at": None}
    return {"source": source, "pr": pr, "diff": diff, "diff_bytes": len(diff.encode()),
            "cached": False, "rate_limit": None}


client = TestClient(api.app)


def test_route_success(monkeypatch):
    monkeypatch.setattr(gp, "fetch_pr", lambda o, r, n, token=None: fake_fetch(o, r, n))
    res = client.post("/v1/github/pr", json={"url": "https://github.com/fastapi/fastapi/pull/16802/files"})
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"source", "pr", "diff", "diff_bytes", "cached", "rate_limit"}
    assert body["source"]["number"] == 16802


def test_route_invalid_url_400():
    res = client.post("/v1/github/pr", json={"url": "https://evil.com/github.com/o/r/pull/1"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "invalid_url"


def test_route_missing_body_is_422():
    assert client.post("/v1/github/pr", json={}).status_code == 422


@pytest.mark.parametrize("exc,status,code", [
    (GitHubPRError(404, "not_found", "nope"), 404, "not_found"),
    (GitHubPRError(413, "too_large", "big", diff_bytes=None, limit_bytes=131072,
                   changed_files=1, additions=1, deletions=1), 413, "too_large"),
    (GitHubPRError(429, "rate_limited", "slow", reset_epoch=1, token_configured=False), 429, "rate_limited"),
    (GitHubPRError(502, "github_error", "bad"), 502, "github_error"),
    (GitHubPRError(502, "bad_diff", "bad"), 502, "bad_diff"),
    (GitHubPRError(504, "timeout", "slow"), 504, "timeout"),
])
def test_route_error_mapping(monkeypatch, exc, status, code):
    def boom(*_a, **_k):
        raise exc
    monkeypatch.setattr(gp, "fetch_pr", boom)
    res = client.post("/v1/github/pr", json={"url": "o/r#1"})
    assert res.status_code == status and res.json()["error"]["code"] == code
    assert res.json()["error"]["message"]


def test_route_local_rate_limit(monkeypatch):
    monkeypatch.setattr(gp, "fetch_pr", lambda o, r, n, token=None: fake_fetch(o, r, n))
    codes = [client.post("/v1/github/pr", json={"url": "o/r#1"}).status_code for _ in range(gp.LOCAL_RATE_LIMIT)]
    assert set(codes) == {200}
    res = client.post("/v1/github/pr", json={"url": "o/r#1"})
    assert res.status_code == 429 and res.json()["error"]["code"] == "local_rate_limited"
    gp.LIMITER.reset()
    assert client.post("/v1/github/pr", json={"url": "o/r#1"}).status_code == 200


def test_route_response_never_has_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_TOKEN)
    monkeypatch.setattr(gp, "fetch_pr", lambda o, r, n, token=None: fake_fetch(o, r, n))
    assert SECRET_TOKEN not in client.post("/v1/github/pr", json={"url": "o/r#1"}).text


# --------------------------------------------------------------------- /gate

CLEAN = (ROOT / "fixtures" / "prs" / "fastapi-16802-clean.diff").read_text(encoding="utf-8")
URL = "https://github.com/fastapi/fastapi/pull/16802"


def test_gate_pr_url_end_to_end(monkeypatch, hermetic):
    calls = []
    def fetcher(o, r, n, token=None):
        calls.append((o, r, n))
        return fake_fetch(o, r, n, CLEAN)
    monkeypatch.setattr(gp, "fetch_pr", fetcher)
    res = client.post("/gate", json={"pr_url": URL})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verdict"] == "GREEN" and calls == [("fastapi", "fastapi", 16802)]
    assert body["source"] == {
        "type": "github_pr", "url": URL, "owner": "fastapi", "repo": "fastapi", "number": 16802,
        "head_sha": SHA, "base_ref": "main", "head_ref": "feature"}

    raw = Path(hermetic).read_text(encoding="utf-8")
    rec = json.loads(raw.splitlines()[-1])
    assert rec["entry"]["source"] == {
        "type": "github_pr", "url": URL, "owner": "fastapi", "repo": "fastapi", "number": 16802,
        "head_sha": SHA}
    assert CLEAN[:200] not in raw and "diff --git" not in raw and "diff" not in rec["entry"]
    assert worm.verify(str(hermetic))

    listed = client.get("/v1/decisions").json()["items"][0]
    assert listed["source"]["head_sha"] == SHA and listed["source"]["number"] == 16802
    one = client.get(f"/v1/decisions/{body['evidence_id']}").json()
    assert one["source"] == listed["source"]
    recent = client.get("/v1/_debug/recent").json()["requests"][-1]
    assert recent["source"]["url"] == URL
    assert client.get("/v1/ledger/verify").json()["valid"] is True


def test_gate_diff_path_has_no_source(hermetic):
    res = client.post("/gate", json={"diff": CLEAN})
    assert res.status_code == 200 and res.json()["source"] is None
    rec = json.loads(Path(hermetic).read_text(encoding="utf-8").splitlines()[-1])
    assert "source" not in rec["entry"]
    assert "source" not in client.get("/v1/decisions").json()["items"][0]


def test_gate_pr_url_ledger_never_has_token(monkeypatch, hermetic):
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_TOKEN)
    monkeypatch.setattr(gp, "fetch_pr", lambda o, r, n, token=None: fake_fetch(o, r, n, CLEAN))
    res = client.post("/gate", json={"pr_url": URL})
    assert SECRET_TOKEN not in res.text
    assert SECRET_TOKEN not in Path(hermetic).read_text(encoding="utf-8")


@pytest.mark.parametrize("payload", [
    {}, {"diff": "x", "pr_url": URL}, {"repo_url": "https://github.com/o/r"}, {"pr_url": ""},
])
def test_gate_requires_exactly_one_of_diff_or_pr_url(payload):
    assert client.post("/gate", json=payload).status_code == 422


def test_gate_existing_validation_messages_kept():
    msg = client.post("/gate", json={}).json()["detail"][0]["msg"]
    assert "diff is required" in msg
    msg = client.post("/gate", json={"repo_url": "https://github.com/o/r"}).json()["detail"][0]["msg"]
    assert "repo_url-only requests are unsupported" in msg


@pytest.mark.parametrize("exc,status", [
    (GitHubPRError(404, "not_found", "nope"), 404),
    (GitHubPRError(413, "too_large", "big", diff_bytes=None, limit_bytes=131072,
                   changed_files=400, additions=1, deletions=1), 413),
    (GitHubPRError(429, "rate_limited", "slow", reset_epoch=1, token_configured=True), 429),
    (GitHubPRError(502, "github_error", "bad"), 502),
    (GitHubPRError(504, "timeout", "slow"), 504),
])
def test_gate_fetch_errors_are_errors_not_red_verdicts(monkeypatch, hermetic, exc, status):
    def boom(*_a, **_k):
        raise exc
    monkeypatch.setattr(gp, "fetch_pr", boom)
    res = client.post("/gate", json={"pr_url": URL})
    assert res.status_code == status
    assert "verdict" not in res.json() and res.json()["error"]["code"] == exc.code
    assert not Path(hermetic).exists()  # no gate run, no ledger row


def test_gate_invalid_pr_url_400(hermetic):
    res = client.post("/gate", json={"pr_url": "https://evil.com/o/r/pull/1"})
    assert res.status_code == 400 and res.json()["error"]["code"] == "invalid_url"
    assert not Path(hermetic).exists()


def test_gate_pr_url_not_ready_does_not_fetch(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "PREWARM_RECEIPT_PATH", tmp_path / "missing.json")
    monkeypatch.setattr(gp, "fetch_pr", lambda *_a, **_k: pytest.fail("must not fetch"))
    res = client.post("/gate", json={"pr_url": URL})
    assert res.status_code == 503 and res.json()["verdict"] == "RED"


def test_gate_pr_url_shares_local_rate_limit(monkeypatch):
    monkeypatch.setattr(gp, "fetch_pr", lambda o, r, n, token=None: fake_fetch(o, r, n, CLEAN))
    for _ in range(gp.LOCAL_RATE_LIMIT):
        assert client.post("/v1/github/pr", json={"url": URL}).status_code == 200
    res = client.post("/gate", json={"pr_url": URL})
    assert res.status_code == 429 and res.json()["error"]["code"] == "local_rate_limited"


# ------------------------------------------------------- reason ordering (#6)

def test_11560_first_reason_is_the_auth_rule_even_with_pii_note():
    from src.guard.auth_rules import REASON_CODE
    diff = (ROOT / "fixtures" / "prs" / "fastapi-11560-risky.diff").read_text(encoding="utf-8")
    res = api.build_verdict(
        diff, remediate_fn=None,
        guard_fn=lambda _t: {"label": "safe", "reasons": ["pii_redacted", "lockfile_hunks_elided:2"]})
    assert res["verdict"] == "RED"
    assert res["why"][0].startswith(REASON_CODE)
    assert res["why"].index("pii_redacted") > 0


def test_lockfile_only_diff_with_leak_veto_leads_with_the_cause():
    lock = ("diff --git a/package-lock.json b/package-lock.json\n--- a/package-lock.json\n"
            "+++ b/package-lock.json\n@@ -1 +1 @@\n-1\n+2\n")
    res = api.build_verdict(
        lock, remediate_fn=None,
        sie_results={"guard_label": "safe", "assessment_reasons": ["lockfile_hunks_elided:1", "pii_redacted"]},
        leak_fn=lambda _t: {"verdict": "contaminated", "reason": "verbatim_match"})
    assert res["verdict"] == "RED"
    assert res["why"][0] == "leak:contaminated"
    assert not api.is_informational(res["why"][0])
    assert {"pii_redacted", "lockfile_hunks_elided:1"} <= set(res["why"])


def test_budget_veto_is_listed_first():
    res = api.build_verdict(
        "not python at all {{{", remediate_fn=None, sie_results={"guard_label": "safe"},
        leak_fn=lambda _t: {"verdict": "clean", "metering": [{"served_by": "local", "cost_usd": 5.0}]})
    assert res["verdict"] == "RED" and "budget" in res["why"][0]


def test_narrator_gets_blocking_reasons_only_and_labelled_informational():
    seen = []
    api.build_verdict(
        "not python at all {{{", remediate_fn=None,
        sie_results={"guard_label": "safe", "assessment_reasons": ["pii_redacted"]},
        leak_fn=lambda _t: {"verdict": "contaminated", "reason": "x"},
        narrate_fn=lambda v, reasons, ctx: seen.append((v, reasons, ctx)) or {"text": None})
    (verdict, reasons, ctx), = seen
    assert verdict == "RED" and "leak:contaminated" in reasons and "pii_redacted" not in reasons
    assert "pii_redacted" in ctx["informational_codes"]


def test_narrator_prompt_labels_and_states_only_blocking_decides():
    from src.gate import narrate
    msgs = narrate._build_messages("RED", ["leak:contaminated"], {"informational_codes": ["pii_redacted"]})
    assert "blocking_reason_codes: leak:contaminated" in msgs[1]["content"]
    assert "informational_codes: pii_redacted" in msgs[1]["content"]
    assert "Only the blocking reason codes decide the verdict" in msgs[0]["content"]
