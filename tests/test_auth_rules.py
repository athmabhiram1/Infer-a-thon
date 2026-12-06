"""Deterministic auth-guard veto (PLAN section 5 demo). Offline, no SIE."""
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from src.guard.auth_rules import REASON_CODE, check_auth_guard  # noqa: E402

# Minimal auth-path diff missing an empty-credential guard (the #11560 shape).
VULN_DIFF = """\
diff --git a/fastapi/security/oauth2.py b/fastapi/security/oauth2.py
--- a/fastapi/security/oauth2.py
+++ b/fastapi/security/oauth2.py
@@ -0,0 +1,5 @@
+        authorization = request.headers.get("Authorization")
+        scheme, param = get_authorization_scheme_param(authorization)
+        if not authorization or scheme.lower() != "bearer":
+            return None
+        return param
"""

# Positive control: SAME surface but WITH an empty-credential guard present.
GUARDED_DIFF = """\
diff --git a/fastapi/security/oauth2.py b/fastapi/security/oauth2.py
--- a/fastapi/security/oauth2.py
+++ b/fastapi/security/oauth2.py
@@ -0,0 +1,5 @@
+        authorization = request.headers.get("Authorization")
+        scheme, param = get_authorization_scheme_param(authorization)
+        if not authorization or scheme.lower() != "bearer" or not param:
+            return None
+        return param
"""

# Non-auth source file reading an Authorization header -> rule must not fire.
NON_AUTH_DIFF = """\
diff --git a/app/logging_mw.py b/app/logging_mw.py
--- a/app/logging_mw.py
+++ b/app/logging_mw.py
@@ -0,0 +1,2 @@
+        authorization = request.headers.get("Authorization")
+        scheme, param = get_authorization_scheme_param(authorization)
"""


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_11560_fixture_hits_red():
    hit = check_auth_guard(_read("fixtures/prs/fastapi-11560-risky.diff"))
    assert hit is not None
    assert hit["reasons"][0].startswith(f"{REASON_CODE}:fastapi/security/oauth2.py:")
    assert "human review still required" in hit["reasons"][1]


def test_minimal_vuln_hits_red():
    hit = check_auth_guard(VULN_DIFF)
    assert hit is not None and hit["reasons"][0].startswith(REASON_CODE)


def test_positive_control_guard_present_does_not_fire():
    assert check_auth_guard(GUARDED_DIFF) is None


def test_non_auth_path_not_affected():
    assert check_auth_guard(NON_AUTH_DIFF) is None


def test_16802_clean_not_affected():
    assert check_auth_guard(_read("fixtures/prs/fastapi-16802-clean.diff")) is None


def test_16849_dependabot_not_affected():
    assert check_auth_guard(_read("fixtures/prs/fastapi-16849-dependabot-trimmed.diff")) is None


def test_parse_error_with_auth_path_fails_closed():
    broken = "diff --git a/fastapi/security/oauth2.py b/fastapi/security/oauth2.py\n+++ b/fastapi/security/oauth2.py\n@@ garbage @@\n"
    hit = check_auth_guard(broken)
    assert hit is not None and hit["reasons"][0] == "auth_rule_parse_error"


def test_parse_error_without_auth_path_not_affected():
    assert check_auth_guard("\x00 not a diff") is None
    assert check_auth_guard("diff --git a/README.md b/README.md\n@@ garbage @@\n") is None


# ---- end to end through build_verdict (offline guard stand-in = safe) --------
import pytest  # noqa: E402

import src.api.main as api  # noqa: E402
import src.gate.router as router  # noqa: E402


@pytest.fixture(autouse=True)
def _offline_rerank(monkeypatch):
    monkeypatch.setattr(
        router, "rerank_hint",
        lambda q, c, rules: {**router.exemplar_hint(q, list(c), path="NUL"), "metering": []})


def _safe_guard(_text):
    return {"label": "safe", "raw": {}}


def _verdict(diff):
    return api.build_verdict(diff, guard_fn=_safe_guard, remediate_fn=None)


def test_e2e_11560_is_red_even_with_safe_guard_vote():
    res = _verdict(_read("fixtures/prs/fastapi-11560-risky.diff"))
    assert res["verdict"] == "RED"
    assert any(w.startswith(REASON_CODE) for w in res["why"])
    assert "auth_surface_changed" in res["why"]
    assert res["tests_to_run"], "router tests_to_run must be surfaced"


def test_e2e_guarded_auth_change_is_not_red():
    res = _verdict(GUARDED_DIFF)
    assert res["verdict"] != "RED"
    assert not any(w.startswith(REASON_CODE) for w in res["why"])


@pytest.mark.parametrize("name", ["fastapi-16802-clean.diff", "fastapi-16849-dependabot-trimmed.diff"])
def test_e2e_fast_low_risk_diffs_can_be_green(name):
    res = _verdict(_read(f"fixtures/prs/{name}"))
    assert res["verdict"] == "GREEN"
    assert "low_risk_paths_only" in res["why"]
    assert res["tests_to_run"] == []


def test_e2e_quarantine_never_green():
    res = _verdict("def f():\n    return 1\n")
    assert res["verdict"] != "GREEN"
