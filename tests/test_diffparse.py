import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from gate.diffparse import looks_like_diff, parse_diff  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _fx(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8", newline="") as f:
        return f.read()


MOD = (
    "diff --git a/a.py b/a.py\nindex 1..2 100644\n--- a/a.py\n+++ b/a.py\n"
    "@@ -1,3 +1,4 @@ def f():\n x = 1\n-y = 2\n+y = 3\n+z = 4\n w = 5\n"
)


def test_modify_lines_and_numbers():
    r = parse_diff(MOD)
    assert r.ok and len(r.files) == 1
    f = r.files[0]
    assert (f.path, f.status, f.binary) == ("a.py", "modify", False)
    h = f.hunks[0]
    assert (h.old_start, h.old_len, h.new_start, h.new_len, h.section) == (1, 3, 1, 4, "def f():")
    assert f.added_lines() == [(2, "y = 3"), (3, "z = 4")]
    assert f.removed_lines() == [(2, "y = 2")]


def test_add_file_dev_null():
    d = ("diff --git a/n.py b/n.py\nnew file mode 100644\n--- /dev/null\n+++ b/n.py\n"
         "@@ -0,0 +1,2 @@\n+a = 1\n+b = 2\n")
    f = parse_diff(d).files[0]
    assert f.status == "add" and f.old_path is None and f.new_path == "n.py"
    assert len(f.added_lines()) == 2


def test_delete_file():
    d = ("diff --git a/o.py b/o.py\ndeleted file mode 100644\n--- a/o.py\n+++ /dev/null\n"
         "@@ -1 +0,0 @@\n-a = 1\n")
    f = parse_diff(d).files[0]
    assert f.status == "delete" and f.new_path is None and f.path == "o.py"


def test_rename_without_hunks():
    d = ("diff --git a/old.py b/new.py\nsimilarity index 100%\nrename from old.py\nrename to new.py\n")
    r = parse_diff(d)
    assert r.ok
    assert (r.files[0].status, r.files[0].old_path, r.files[0].new_path) == ("rename", "old.py", "new.py")


def test_rename_with_edit():
    d = ("diff --git a/old.py b/new.py\nsimilarity index 80%\nrename from old.py\nrename to new.py\n"
         "--- a/old.py\n+++ b/new.py\n@@ -1 +1 @@\n-a\n+b\n")
    f = parse_diff(d).files[0]
    assert f.status == "rename" and f.similarity == 80 and len(f.hunks) == 1


def test_binary_files_differ_and_git_binary_patch():
    d = ("diff --git a/i.png b/i.png\nindex 1..2 100644\nBinary files a/i.png and b/i.png differ\n"
         "diff --git a/j.bin b/j.bin\nnew file mode 100644\nGIT binary patch\nliteral 3\nKcmZ?bAAA\n\n"
         "diff --git a/k.py b/k.py\n--- a/k.py\n+++ b/k.py\n@@ -1 +1 @@\n-a\n+b\n")
    r = parse_diff(d)
    assert r.ok
    assert [f.binary for f in r.files] == [True, True, False]
    assert r.files[2].added_lines() == [(1, "b")]


def test_no_newline_marker():
    d = "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n\\ No newline at end of file\n"
    r = parse_diff(d)
    assert r.ok
    ls = r.files[0].hunks[0].lines
    assert [(ln.kind, ln.no_newline) for ln in ls] == [("del", True), ("add", True)]


def test_crlf_input_and_plain_diff_timestamps():
    d = MOD.replace("\n", "\r\n")
    f = parse_diff(d).files[0]
    assert f.added_lines()[0] == (2, "y = 3")
    plain = "--- a.txt\t2020-01-01 00:00:00\n+++ b.txt\t2020-01-02 00:00:00\n@@ -1 +1 @@\n-a\n+b\n"
    g = parse_diff(plain).files[0]
    assert (g.old_path, g.new_path, g.status) == ("a.txt", "b.txt", "rename")


def test_default_hunk_len_and_blank_context():
    d = "--- a/x\n+++ b/x\n@@ -3,2 +3,3 @@\n a\n\n+c\n"  # bare "" line == blank context
    r = parse_diff(d)
    assert r.ok
    assert [ln.kind for ln in r.files[0].hunks[0].lines] == ["ctx", "ctx", "add"]


def test_dash_lines_inside_hunk_are_content():
    d = "--- a/x\n+++ b/x\n@@ -1,2 +1,1 @@\n--- old line\n ctx\n"
    r = parse_diff(d)
    assert r.ok and r.files[0].removed_lines() == [(1, "-- old line")]


def test_multi_file_split():
    d = MOD + MOD.replace("a.py", "b.py")
    assert [f.path for f in parse_diff(d).files] == ["a.py", "b.py"]


import pytest  # noqa: E402


@pytest.mark.parametrize("bad", [
    "", "   \n", "hello world\nnot a diff", "@@ -1 +1 @@\n-a\n+b\n", None, 123,
    "--- a/x\n+++ b/x\n@@ -1,5 +1,5 @@\n a\n",           # truncated hunk
    "--- a/x\n+++ b/x\n@@ garbage @@\n",                  # bad hunk header
    "diff --git weird header\n",                         # bad git header
    "a\x00b", "@@@ -1,2 -1,2 +1,2 @@@\n x\n",
])
def test_malformed_never_raises_and_reports_error(bad):
    r = parse_diff(bad)
    assert not r.ok and r.errors


def test_looks_like_diff():
    assert looks_like_diff(MOD) and not looks_like_diff("def f():\n    pass\n")
    assert not looks_like_diff(None)


@pytest.mark.parametrize("name,files", [
    ("fastapi-16802-clean.diff", 3), ("fastapi-11560-risky.diff", 6),
    ("fastapi-16849-dependabot-trimmed.diff", 2),
])
def test_real_fixtures_parse_clean(name, files):
    r = parse_diff(_fx("fixtures", "prs", name))
    assert r.ok and len(r.files) == files and all(f.hunks for f in r.files)


def test_added_lines_match_hunk_counts_on_real_fixture():
    r = parse_diff(_fx("fixtures", "prs", "fastapi-11560-risky.diff"))
    for f in r.files:
        for h in f.hunks:
            assert len([x for x in h.lines if x.kind != "add"]) == h.old_len
            assert len([x for x in h.lines if x.kind != "del"]) == h.new_len
