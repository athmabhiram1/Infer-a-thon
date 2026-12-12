"""Sandbox safety tests: patch applier, env scrub, timeout, network block."""
import os
import sys

import pytest

sys.path.insert(0, "src")
sys.path.insert(0, ".")
from agent import sandbox as sbx  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(ROOT, "fixtures", "cart", "project")


def _hdr(path, extra=""):
    return (f"diff --git a/{path} b/{path}\n{extra}--- a/{path}\n+++ b/{path}\n"
            "@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n")


@pytest.mark.parametrize("path", ["../evil.py", "a/../../evil.py", "/etc/passwd",
                                  "C:/Windows/x.py", "a\\b.py", ".git/config"])
def test_rejects_unsafe_paths(tmp_path, path):
    with pytest.raises(sbx.PatchError):
        sbx.apply_patch(_hdr(path), str(tmp_path))


def test_rejects_symlink_entry(tmp_path):
    diff = ("diff --git a/link b/link\nnew file mode 120000\n--- /dev/null\n+++ b/link\n"
            "@@ -0,0 +1,1 @@\n+../../.env\n")
    with pytest.raises(sbx.PatchError, match="symlink"):
        sbx.apply_patch(diff, str(tmp_path))


def test_rejects_existing_symlink_target(tmp_path):
    (tmp_path / "real.py").write_text("x = 1\n")
    try:
        os.symlink(str(tmp_path / "real.py"), str(tmp_path / "t.py"))
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this host")
    with pytest.raises(sbx.PatchError, match="symlink"):
        sbx.apply_patch(_hdr("t.py"), str(tmp_path))


def test_rejects_oversized_delete_rename_binary(tmp_path):
    with pytest.raises(sbx.PatchError, match="128 KiB"):
        sbx.parse_patch(_hdr("a.py") + "+" + "x" * (129 * 1024) + "\n")
    for bad in ("deleted file mode 100644\n", "rename from a.py\n", "similarity index 90%\n"):
        with pytest.raises(sbx.PatchError):
            sbx.parse_patch(_hdr("a.py", bad))
    with pytest.raises(sbx.PatchError, match="binary"):
        sbx.parse_patch("diff --git a/a.png b/a.png\nGIT binary patch\nliteral 1\n")


def test_context_mismatch_and_truncated_hunk_rejected(tmp_path):
    (tmp_path / "a.py").write_text("z = 9\n")
    with pytest.raises(sbx.PatchError, match="context mismatch"):
        sbx.apply_patch(_hdr("a.py"), str(tmp_path))
    with pytest.raises(sbx.PatchError, match="length mismatch"):
        sbx.parse_patch("--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,3 @@\n x\n")
    assert (tmp_path / "a.py").read_text() == "z = 9\n"


def test_applies_valid_patch_and_reports_added_lines(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    res = sbx.apply_patch(_hdr("a.py"), str(tmp_path))
    assert (tmp_path / "a.py").read_text() == "x = 1\ny = 2\n"
    assert res["added_lines"] == {"a.py": [2]}


def test_scrubbed_env_has_no_secrets(monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("SOME_TOKEN", "t")
    env = sbx.scrubbed_env()
    assert "SIE_API_KEY" not in env and "SOME_TOKEN" not in env
    assert not any("KEY" in k or "TOKEN" in k or "SECRET" in k for k in env)


def _project(tmp_path, test_src):
    proj = tmp_path / "p"
    (proj / "tests").mkdir(parents=True)
    (proj / "tests" / "test_x.py").write_text(test_src, encoding="utf-8")
    return str(proj)


def test_child_process_does_not_see_sie_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", "sk-test-not-real")
    proj = _project(tmp_path, "import os\n\n\ndef test_env():\n"
                    "    assert 'SIE_API_KEY' not in os.environ\n"
                    "    assert not [k for k in os.environ if 'SECRET' in k or 'TOKEN' in k]\n")
    res = sbx.run_pytest(proj, [], str(tmp_path / "plug"))
    assert res["exit_code"] == 0 and res["passed"] == 1, res["tail"]


def test_timeout_kills_child(tmp_path):
    proj = _project(tmp_path, "import time\n\n\ndef test_hang():\n    time.sleep(60)\n")
    res = sbx.run_pytest(proj, [], str(tmp_path / "plug"), timeout_s=3)
    assert res["timed_out"] is True and res["exit_code"] is None


def test_network_connect_is_blocked_in_child(tmp_path):
    proj = _project(tmp_path, "import socket\n\n\ndef test_net():\n"
                    "    try:\n        socket.create_connection(('127.0.0.1', 9), timeout=1)\n"
                    "    except OSError:\n        return\n    raise AssertionError('connected')\n")
    res = sbx.run_pytest(proj, [], str(tmp_path / "plug"))
    assert res["exit_code"] == 0, res["tail"]


def test_trace_resolves_each_filename_once(tmp_path):
    proj = _project(tmp_path, "import os\nimport mod\n\n\ndef test_cached():\n"
                    "    real = os.path.realpath\n    calls = []\n\n"
                    "    def spy(p, *a, **k):\n        calls.append(p)\n        return real(p, *a, **k)\n\n"
                    "    os.path.realpath = spy\n    try:\n        for _ in range(300):\n            mod.f()\n"
                    "    finally:\n        os.path.realpath = real\n    assert len(calls) < 30, len(calls)\n")
    mod = os.path.join(proj, "mod.py")
    with open(mod, "w", encoding="utf-8") as fh:
        fh.write("def f():\n    return 1\n")
    out = str(tmp_path / "trace.json")
    res = sbx.run_pytest(proj, [], str(tmp_path / "plug"), trace_targets={mod: [2]}, trace_out=out)
    assert res["exit_code"] == 0, res["tail"]
    assert 2 in list(res["hits"].values())[0]

def test_check_test_source_rejects_escape_hatches():
    for src in ("import socket\n", "import subprocess\n", "from urllib.request import urlopen\n",
                "import os\nos.system('x')\n", "x = open('/etc/passwd')\n", "eval('1')\n",
                "def broken(:\n"):
        assert sbx.check_test_source(src), src
    assert sbx.check_test_source("import pytest\nfrom cart import cart_total\n\n"
                                 "def test_a():\n    assert cart_total([]) == 0\n") is None


def test_copy_project_leaves_source_untouched(tmp_path):
    dest = sbx.copy_project(PROJECT, str(tmp_path / "copy"))
    assert os.path.isfile(os.path.join(dest, "cart.py"))
    assert os.path.realpath(dest) != os.path.realpath(PROJECT)
