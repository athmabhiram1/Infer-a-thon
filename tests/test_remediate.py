"""Remediation loop tests. Offline: the LLM is an injected stand-in."""
import hashlib
import os
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")
from agent import llm as llm_mod  # noqa: E402
from agent.remediate import remediate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CART = os.path.join(ROOT, "fixtures", "cart")
RULES = {"models": {"remediate": "Qwen/Qwen3.8-27B-FP8"}, "thresholds": {}}
GOOD_TEST = (
    "```python\nfrom cart import cart_total\n\n\n"
    "def test_bulk_discount_applies_at_ten():\n"
    "    assert cart_total([{\"price\": 100, \"qty\": 10}]) == 950\n```"
)
UNCOVERED_TEST = (
    "```python\nfrom cart import cart_total\n\n\n"
    "def test_single_item():\n"
    "    assert cart_total([{\"price\": 100, \"qty\": 1}]) == 100\n```"
)
WRONG_TEST = (
    "```python\nfrom cart import cart_total\n\n\n"
    "def test_bulk_wrong_expectation():\n"
    "    assert cart_total([{\"price\": 100, \"qty\": 10}]) == 1000\n```"
)
EVIL_TEST = "```python\nimport subprocess\n\n\ndef test_x():\n    subprocess.run(['whoami'])\n```"


def _diff():
    with open(os.path.join(CART, "change.diff"), encoding="utf-8") as fh:
        return fh.read()


def _fake(text, metering=None):
    calls = []

    def fn(prompt):
        calls.append(prompt)
        return {"text": text, "model": "Qwen/Qwen3.8-27B-FP8", "metering": metering}
    fn.calls = calls
    return fn


def test_block_stays_blocked(tmp_path):
    out = remediate("AKIAIOSFODNN7EXAMPLE leak", ["test_x"], str(tmp_path / "box"), RULES)
    assert out["verdict"] == "RED" and out["attempts"] == 0
    assert out["status"] == "failed"


def test_non_diff_text_is_failed_not_verified(tmp_path):
    out = remediate("rename currency_symbol", ["test_format.py"], str(tmp_path / "box"), RULES,
                    llm=_fake(GOOD_TEST), max_attempts=2)
    assert out["status"] == "failed" and out["verdict"] == "YELLOW"
    assert out["pytest"]["exit_code"] is None and out["test_file"] is None
    assert list(tmp_path.rglob("test_placeholder.py")) == []


def test_verified_path_cart_total(tmp_path):
    fake = _fake(GOOD_TEST, metering={"credits_debited": 0.25, "served_by": "serverless"})
    diff = _diff()
    out = remediate(diff, ["cart_total"], str(tmp_path / "box"), RULES, llm=fake)
    assert out["status"] == "verified", out
    assert out["patch_sha256"] == hashlib.sha256(diff.encode()).hexdigest()
    assert out["test_file"] == "tests/test_batongate_cart_total.py"
    assert out["test_sha256"] == hashlib.sha256(out["test_source"].encode()).hexdigest()
    assert out["pytest"]["exit_code"] == 0 and out["pytest"]["passed"] >= 4
    assert out["coverage"]["hit_lines"] >= 1 and out["coverage"]["changed_function"] == "cart_total"
    assert out["model"] == "Qwen/Qwen3.8-27B-FP8"
    assert out["metering"]["credits_debited"] == 0.25
    assert out["verdict"] == "YELLOW"  # remediate never says GREEN; the gate decides
    assert len(fake.calls) == 1 and "untrusted" in fake.calls[0]


def test_real_repo_fixture_is_never_mutated(tmp_path):
    cart_py = os.path.join(CART, "project", "cart.py")
    before = open(cart_py, "rb").read()
    remediate(_diff(), [], str(tmp_path / "box"), RULES, llm=_fake(GOOD_TEST))
    assert open(cart_py, "rb").read() == before
    assert not os.path.exists(os.path.join(CART, "project", "tests", "test_batongate_cart_total.py"))


def test_passing_test_that_misses_changed_lines_is_not_verified(tmp_path):
    out = remediate(_diff(), [], str(tmp_path / "box"), RULES, llm=_fake(UNCOVERED_TEST),
                    max_attempts=1)
    assert out["status"] == "failed"
    assert out["pytest"]["exit_code"] == 0  # tests pass, coverage check is what fails
    assert 0 < out["coverage"]["hit_lines"] < out["coverage"]["target_lines"]


def test_failing_test_is_failed_and_bounded(tmp_path):
    fake = _fake(WRONG_TEST)
    out = remediate(_diff(), [], str(tmp_path / "box"), RULES, llm=fake, max_attempts=2)
    assert out["status"] == "failed" and out["attempts"] == 2 and len(fake.calls) == 2
    assert out["pytest"]["exit_code"] not in (0, None)
    assert "Your previous test did not verify" in fake.calls[1]


def test_unsafe_generated_test_is_rejected_before_running(tmp_path):
    out = remediate(_diff(), [], str(tmp_path / "box"), RULES, llm=_fake(EVIL_TEST), max_attempts=1)
    assert out["status"] == "failed" and "forbidden import" in out["reason"]
    assert out["pytest"]["exit_code"] is None


def test_llm_error_is_unavailable_never_raises(tmp_path):
    def boom(prompt):
        raise RuntimeError("503 PROVISIONING")
    out = remediate(_diff(), [], str(tmp_path / "box"), RULES, llm=boom)
    assert out["status"] == "unavailable" and out["verdict"] == "YELLOW"


def test_default_llm_without_sdk_is_unavailable(tmp_path, monkeypatch):
    def no_client(purpose="generate", base_url=None):
        raise RuntimeError("sie-sdk is not installed")
    import importlib
    for name in ("src.gate.sie_client", "gate.sie_client"):
        try:
            monkeypatch.setattr(importlib.import_module(name), "make_client", no_client)
        except ImportError:
            pass
    out = remediate(_diff(), [], str(tmp_path / "box"), RULES)
    assert out["status"] == "unavailable"


def test_no_matching_project_is_unavailable(tmp_path):
    diff = ("diff --git a/nothing_here.py b/nothing_here.py\n--- a/nothing_here.py\n"
            "+++ b/nothing_here.py\n@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n")
    out = remediate(diff, [], str(tmp_path / "box"), RULES, llm=_fake(GOOD_TEST))
    assert out["status"] == "unavailable" and "remediation pending" in out["reason"]


def test_llm_adapter_calls_chat_completions_with_rules_model():
    seen = {}

    class Client:
        def chat_completions(self, model, messages, **kw):
            seen.update(model=model, messages=messages, kw=kw)
            return {"choices": [{"message": {"content": "<think>x</think>```python\npass\n```"}}],
                    "request": {"served_by": "serverless", "credits_debited": 0.1}}
    out = llm_mod.complete("hi", RULES, client=Client())
    assert seen["model"] == "Qwen/Qwen3.8-27B-FP8"
    assert seen["messages"] == [{"role": "user", "content": "hi"}]
    assert seen["kw"]["temperature"] == 0 and "max_completion_tokens" in seen["kw"]
    assert llm_mod.extract_python(out["text"]).strip() == "pass"
    assert out["model"] == "Qwen/Qwen3.8-27B-FP8"


def test_loop_is_bounded(tmp_path):
    fake = _fake(WRONG_TEST)
    out = remediate(_diff(), ["t"], str(tmp_path / "b"), RULES, llm=fake, max_attempts=1)
    assert out["attempts"] <= 1 and len(fake.calls) == 1
