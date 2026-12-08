import copy
import json

import httpx

from src.gate import decide as dm

RULES = {"models": {"decide": "fastino/GLiNER2.5-Decide"}, "demo": {"provision_timeout_s": 5},
         "thresholds": {"decide_blocks_merge_max_p": 0.3, "decide_risk_max_level": 1.5}}
SUMMARY = {"verdict": "allow", "route": "main", "reasons": ["clean"], "file_count": 2}


def ok_body(choice="merge_ready", conf=0.8, p_block=0.1, risk=(0.8, 0.15, 0.05)):
    probs = {"merge_ready": 0.1, "needs_review": 0.1, "block": 0.1}
    probs[choice] = 0.8
    return {"answers": [
        {"type": "predicate", "name": "blocks_merge", "probability": p_block},
        {"type": "choice", "name": "merge_readiness", "choice": choice, "confidence": conf,
         "probabilities": [{"value": k, "probability": v} for k, v in probs.items()]},
        {"type": "score", "name": "risk", "score": sum(p * (i + 1) for i, p in enumerate(risk)),
         "probabilities": [{"label": lv, "probability": p}
                           for lv, p in zip(("low", "medium", "high"), risk)]}],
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
    qs = b["questions"]
    assert [(q["type"], q["name"]) for q in qs] == [
        ("predicate", "blocks_merge"), ("choice", "merge_readiness"), ("score", "risk")]
    assert [c["value"] for c in qs[1]["choices"]] == list(dm.CHOICES)
    assert [lv["label"] for lv in qs[2]["levels"]] == ["low", "medium", "high"]
    assert "verdict: allow" in b["input"]


def _with(idx, **kw):
    body = ok_body()
    body["answers"][idx] = dict(body["answers"][idx], **kw)
    return body
def test_malformed_responses():
    good = ok_body()
    bodies = [{}, {"answers": []}, {"answers": good["answers"][:2]},
              {"answers": good["answers"] + good["answers"][:1]},
              {"answers": list(reversed(good["answers"]))},
              {"answers": [good["answers"][1], good["answers"][0], good["answers"][2]]},
              _with(0, probability=1.5), _with(0, probability="0.1"), _with(0, probability=True),
              _with(1, choice="ship_it"), _with(1, confidence=2), _with(1, probabilities=[]),
              _with(2, probabilities=[]), _with(2, score="low"),
              _with(2, probabilities=[{"label": "low", "probability": 2}] * 3),
              _with(0, name="other")]
    for body in bodies:
        out = go(lambda r, b=body: httpx.Response(200, json=b))
        assert out["decision"] is None and not out["served"] and not out["merge_ready"]
        assert out["error"].startswith("malformed response")
    out = go(lambda r: httpx.Response(200, content=b"not json"))
    assert out["decision"] is None and out["error"] and not out["merge_ready"]
def test_partial_failure_nulls_only_that_question():
    out = go(lambda r: httpx.Response(200, json=_with(2, score="x")))
    assert out["answers"]["risk"] is None and out["answers"]["blocks_merge"] is not None
    assert out["answers"]["merge_readiness"]["choice"] == "merge_ready"
    assert out["merge_ready"] is False and out["served"] is False and out["decision"] is None
def test_merge_ready_thresholds():
    def run(rules=RULES, **kw):
        return dm.decide_merge_ready(SUMMARY, rules=rules, client=client_for(
            lambda r: httpx.Response(200, json=ok_body(**kw))))
    assert run()["merge_ready"] is True
    assert run(p_block=0.3)["merge_ready"] is True and run(p_block=0.31)["merge_ready"] is False
    assert run(risk=(0.2, 0.8, 0.0))["merge_ready"] is False          # level 1.8 > 1.5
    assert run(risk=(0.5, 0.5, 0.0))["merge_ready"] is True           # level 1.5 <= 1.5
    assert run(choice="needs_review")["merge_ready"] is False
    loose = dict(RULES, thresholds={"decide_blocks_merge_max_p": 0.9, "decide_risk_max_level": 3})
    assert run(loose, p_block=0.8, risk=(0.0, 0.0, 1.0))["merge_ready"] is True
    tight = dict(RULES, thresholds={"decide_blocks_merge_max_p": 0.05, "decide_risk_max_level": 1.5})
    assert run(tight)["merge_ready"] is False
    for missing in ({}, {"decide_blocks_merge_max_p": 0.3}, {"decide_risk_max_level": "x"}):
        out = run(dict(RULES, thresholds=missing))
        assert out["merge_ready"] is False and out["served"] is True   # fail closed
def test_rules_yaml_has_threshold_keys():
    import yaml, pathlib
    th = yaml.safe_load(pathlib.Path(dm.__file__).parents[2].joinpath("rules.yaml")
                        .read_text(encoding="utf-8"))["thresholds"]
    assert 0 <= th["decide_blocks_merge_max_p"] <= 1 and 1 <= th["decide_risk_max_level"] <= 3
def test_probabilities_verbatim_and_advisory_shape():
    out = go(lambda r: httpx.Response(200, json=ok_body("merge_ready", 0.8, 0.12)))
    body = ok_body("merge_ready", 0.8, 0.12)
    assert out["probabilities"]["blocks_merge"] == 0.12
    assert out["probabilities"]["merge_readiness"] == body["answers"][1]["probabilities"]
    assert out["probabilities"]["risk"] == body["answers"][2]["probabilities"]
    adv = out["advisory"]
    assert adv["merge_ready"] is True and adv["decision"] == "merge_ready"
    assert set(adv) == {"merge_ready", "decision", "confidence", "blocks_merge", "risk", "probabilities"}
def test_score_probabilities_as_index_map():
    body = ok_body()
    body["answers"][2]["probabilities"] = {"0": 0.8, "1": 0.15, "2": 0.05}
    out = go(lambda r: httpx.Response(200, json=body))
    assert out["served"] and out["merge_ready"]
def test_timeout():
    def slow(req):
        raise httpx.ReadTimeout("slow")
    out = go(slow)
    assert out["decision"] is None and not out["served"] and not out["merge_ready"]
    assert "ReadTimeout" in out["error"]
def test_http_error_and_exception():
    out = go(lambda r: httpx.Response(422, json={"error": "x"}))
    assert out["decision"] is None and out["error"] == "HTTP 422"
    out = go(lambda r: httpx.Response(400, json={"error": "input too long"}))
    assert out["error"] == "HTTP 400" and not out["served"] and not out["merge_ready"]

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
