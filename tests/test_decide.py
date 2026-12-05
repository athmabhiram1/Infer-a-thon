import copy
import json

import httpx

from src.gate import decide as dm

RULES = {"models": {"decide": "fastino/GLiNER2.5-Decide"}, "demo": {"provision_timeout_s": 5}}
SUMMARY = {"verdict": "allow", "route": "main", "reasons": ["clean"], "file_count": 2}


def ok_body(choice="merge_ready", conf=0.8):
    probs = {"merge_ready": 0.1, "needs_review": 0.1, "block": 0.1}
    probs[choice] = 0.8
    return {"answers": [{"type": "choice", "name": "merge_readiness", "choice": choice,
                         "confidence": conf,
                         "probabilities": [{"value": k, "probability": v} for k, v in probs.items()]}],
            "usage": {"input_tokens": 12}}


def client_for(handler):
    return httpx.Client(base_url="http://sie.test", transport=httpx.MockTransport(handler))


def go(handler, summary=SUMMARY):
    return dm.decide_merge_ready(summary, client=client_for(handler), rules=RULES)


def test_success_and_request_shape():
    seen = {}

    def h(req):
        seen["path"], seen["body"] = req.url.path, json.loads(req.content)
        return httpx.Response(200, json=ok_body("needs_review", 0.6))

    out = go(h)
    assert out["decision"] == "needs_review" and out["confidence"] == 0.6 and out["served"]
    assert out["error"] is None and out["model"] == "fastino/GLiNER2.5-Decide"
    assert seen["path"] == "/v1/decisions"
    b = seen["body"]
    assert set(b) == {"model", "input", "questions"} and b["model"] == out["model"]
    q = b["questions"][0]
    assert q["type"] == "choice" and [c["value"] for c in q["choices"]] == list(dm.CHOICES)
    assert "verdict: allow" in b["input"]


def test_malformed_responses():
    bodies = [{}, {"answers": []}, {"answers": [{"type": "choice", "choice": "ship_it",
                                                  "confidence": 0.5, "probabilities": []}]},
              dict(ok_body(), answers=[dict(ok_body()["answers"][0], confidence=2)]),
              dict(ok_body(), answers=[dict(ok_body()["answers"][0], probabilities=[])])]
    for body in bodies:
        out = go(lambda r, b=body: httpx.Response(200, json=b))
        assert out["decision"] is None and not out["served"] and out["error"] == "malformed response"
    out = go(lambda r: httpx.Response(200, content=b"not json"))
    assert out["decision"] is None and out["error"]


def test_http_error_and_exception():
    out = go(lambda r: httpx.Response(422, json={"error": "x"}))
    assert out["decision"] is None and out["error"] == "HTTP 422"

    def boom(req):
        raise httpx.ConnectError("down")

    out = go(boom)
    assert out["decision"] is None and "ConnectError" in out["error"]


def test_503_retry_then_success(monkeypatch):
    monkeypatch.setattr(dm.time, "sleep", lambda s: None)
    calls = []

    def h(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503, headers={"Retry-After": "1"}, json={"code": "MODEL_LOADING"})
        return httpx.Response(200, json=ok_body("block"))

    out = go(h)
    assert out["decision"] == "block" and len(calls) == 3


def test_secret_never_sent():
    seen = {}

    def h(req):
        seen["body"] = req.content.decode()
        return httpx.Response(200, json=ok_body())

    go(h, {"verdict": "allow", "route": "sk-sie-ABCDEF123456", "reasons": ["ghp_" + "a" * 36, "x"]})
    assert "sk-sie" not in seen["body"] and "ghp_" not in seen["body"]


def test_state_length_cap_and_empty():
    assert len(dm.render_state({"reasons": ["a"] * 1000})) <= dm.MAX_STATE_CHARS
    out = go(lambda r: httpx.Response(200, json=ok_body()), {"unknown": 1})
    assert out["decision"] is None and out["error"] == "empty summary"


def test_never_changes_verdict_pure():
    s = copy.deepcopy(SUMMARY)
    out = dm.decide_merge_ready(s, client=client_for(lambda r: httpx.Response(200, json=ok_body("block"))),
                                rules=RULES)
    assert s == SUMMARY and "verdict" not in out and out["decision"] == "block"
