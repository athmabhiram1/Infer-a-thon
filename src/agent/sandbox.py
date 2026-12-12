"""Sandboxed patch application and pytest execution for remediation.

Best-effort isolation, not a security boundary. What it does enforce:

* the project is COPIED into a fresh directory; the real repo is never touched
* the diff is parsed by a strict applier that rejects absolute paths, ``..``
  traversal, drive letters, symlink entries (mode 120000), renames, binary
  patches, deleted files, and oversized input (128 KiB, the gate limit)
* the generated test file is written only inside the copied project
* pytest runs in a child process with a 60 s hard timeout (process tree is
  killed), an ALLOW-LIST environment (no SIE_API_KEY or any other secret) and
  a plugin that makes socket connects raise (best effort, not a firewall)
* a line tracer records which added lines of the changed code the new test
  actually executed (coverage-lite; no third-party coverage package needed)

Limits (documented honestly): a hostile test could still read files the OS
user can read. ``check_test_source`` rejects the obvious escape hatches
(subprocess, socket, ctypes, network libraries, os.system, ...) before the
test is ever run, and the caller treats the test as untrusted regardless.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

MAX_DIFF_BYTES = 128 * 1024
MAX_FILE_BYTES = 512 * 1024
PYTEST_TIMEOUT_S = 60
TAIL_CHARS = 1500

# Environment variables the child may inherit. Everything else is dropped, so
# SIE_API_KEY / tokens / .env contents can never reach generated test code.
_ENV_ALLOW = ("SystemRoot", "SYSTEMROOT", "windir", "COMSPEC", "PATHEXT",
              "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "PATH")

_FORBIDDEN_IMPORTS = frozenset({
    "socket", "subprocess", "ctypes", "requests", "httpx", "urllib", "urllib3",
    "http", "ftplib", "smtplib", "telnetlib", "asyncio", "multiprocessing",
    "shutil", "pty", "webbrowser", "aiohttp", "xmlrpc", "sie_sdk",
})
_FORBIDDEN_CALLS = frozenset({"eval", "exec", "compile", "__import__", "open"})
_FORBIDDEN_ATTRS = frozenset({"system", "popen", "spawn", "fork", "execv",
                              "execve", "startfile", "environ", "getenv",
                              "rmtree", "remove", "unlink"})


class PatchError(ValueError):
    """The diff is unsafe or does not apply. Message is safe to log."""


@dataclass
class FilePatch:
    path: str
    is_new: bool
    hunks: list = field(default_factory=list)  # (old_start, old_len, new_start, new_len, lines)


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _clean_path(raw: str) -> str:
    p = raw.strip().split("\t")[0].strip()
    if p.startswith('"') or "\x00" in p:
        raise PatchError("quoted/NUL path rejected")
    if p.startswith(("a/", "b/")):
        p = p[2:]
    if not p or p.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", p) or "\\" in p:
        raise PatchError(f"absolute or unsafe path rejected: {p!r}")
    parts = p.split("/")
    if any(part in ("..", "") for part in parts) or parts[0] == ".git" or ".git" in parts:
        raise PatchError(f"path traversal rejected: {p!r}")
    return "/".join(parts)


_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_patch(diff: str) -> list[FilePatch]:
    """Strictly parse a unified/git diff. Raises PatchError on anything odd."""
    if not isinstance(diff, str) or not diff.strip():
        raise PatchError("empty diff")
    if len(diff.encode("utf-8", "replace")) > MAX_DIFF_BYTES:
        raise PatchError("diff exceeds 128 KiB limit")
    lines = diff.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    patches: list[FilePatch] = []
    i = 0
    cur: FilePatch | None = None
    mode_new = False
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("diff --git "):
            cur, mode_new = None, False
            i += 1
        elif ln.startswith(("new file mode ", "deleted file mode ", "old mode ",
                            "new mode ", "similarity index", "rename ", "copy ",
                            "dissimilarity")):
            if ln.startswith("new file mode "):
                if ln.split()[-1] == "120000":
                    raise PatchError("symlink entry (mode 120000) rejected")
                if ln.split()[-1] not in ("100644", "100755"):
                    raise PatchError("unsupported file mode rejected")
                mode_new = True
            elif ln.startswith(("deleted file mode ", "rename ", "copy ", "similarity")):
                raise PatchError("delete/rename/copy rejected")
            elif ln.split()[-1] == "120000":
                raise PatchError("symlink mode rejected")
            i += 1
        elif ln.startswith(("GIT binary patch", "Binary files ")):
            raise PatchError("binary patch rejected")
        elif ln.startswith("--- "):
            if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
                raise PatchError("malformed file header")
            old, new = lines[i][4:].strip(), lines[i + 1][4:].strip()
            if new.startswith("/dev/null"):
                raise PatchError("file deletion rejected")
            is_new = old.startswith("/dev/null") or mode_new
            cur = FilePatch(path=_clean_path(new), is_new=is_new)
            if not is_new and _clean_path(old) != cur.path:
                raise PatchError("rename rejected (old path != new path)")
            patches.append(cur)
            i += 2
        elif ln.startswith("@@"):
            if cur is None:
                raise PatchError("hunk before file header")
            m = _HUNK_RE.match(ln)
            if not m:
                raise PatchError("malformed hunk header")
            os_, ol, ns, nl = (int(m.group(1)), int(m.group(2) or 1),
                               int(m.group(3)), int(m.group(4) or 1))
            i += 1
            body, old_seen, new_seen = [], 0, 0
            while i < len(lines) and (old_seen < ol or new_seen < nl):
                b = lines[i]
                if b.startswith("\\"):
                    i += 1
                    continue
                tag, text = (b[:1], b[1:]) if b else (" ", "")
                if tag == " ":
                    old_seen += 1
                    new_seen += 1
                elif tag == "-":
                    old_seen += 1
                elif tag == "+":
                    new_seen += 1
                else:
                    raise PatchError(f"bad hunk line {i + 1}")
                body.append((tag, text))
                i += 1
            while i < len(lines) and lines[i].startswith("\\"):
                i += 1
            if old_seen != ol or new_seen != nl:
                raise PatchError("hunk length mismatch (truncated or corrupt diff)")
            cur.hunks.append((os_, ol, ns, nl, body))
        elif ln.startswith(("index ", "# ", "From ", "Subject:", "---", "+++")) or not ln.strip():
            i += 1
        else:
            raise PatchError(f"unexpected line {i + 1}: {ln[:40]!r}")
    if not patches:
        raise PatchError("no file patches found")
    return patches


def validate_unified_diff(diff: str) -> list[str]:
    """Return the list of patched paths, or raise PatchError."""
    return [p.path for p in parse_patch(diff)]


def _apply_hunks(old_lines: list[str], fp: FilePatch) -> tuple[list[str], list[int]]:
    out: list[str] = []
    added: list[int] = []
    pos = 0  # index into old_lines
    for os_, _ol, _ns, _nl, body in fp.hunks:
        start = max(os_ - 1, 0) if not fp.is_new else 0
        if start < pos:
            raise PatchError(f"overlapping hunks in {fp.path}")
        out.extend(old_lines[pos:start])
        pos = start
        for tag, text in body:
            if tag in (" ", "-"):
                if pos >= len(old_lines) or old_lines[pos] != text:
                    raise PatchError(f"context mismatch in {fp.path} near old line {pos + 1}")
                if tag == " ":
                    out.append(text)
                pos += 1
            else:
                out.append(text)
                added.append(len(out))
    out.extend(old_lines[pos:])
    return out, added


def apply_patch(diff: str, root: str) -> dict:
    """Apply ``diff`` inside ``root``. Returns {"files": [...], "added_lines": {path: [n]}}.

    Writes only under ``root``. Validates every target with realpath checks.
    All-or-nothing: results are computed in memory first.
    """
    patches = parse_patch(diff)
    root_real = os.path.realpath(root)
    pending: dict[str, str] = {}
    added_map: dict[str, list[int]] = {}
    for fp in patches:
        target = os.path.realpath(os.path.join(root_real, *fp.path.split("/")))
        if os.path.commonpath([root_real, target]) != root_real or target == root_real:
            raise PatchError(f"path escapes sandbox: {fp.path!r}")
        link_probe = os.path.join(root_real, *fp.path.split("/"))
        if os.path.islink(link_probe):
            raise PatchError(f"symlink target rejected: {fp.path!r}")
        if fp.is_new:
            if os.path.exists(target):
                raise PatchError(f"new file already exists: {fp.path!r}")
            old_lines: list[str] = []
        else:
            if not os.path.isfile(target):
                raise PatchError(f"file to patch not found: {fp.path!r}")
            if os.path.getsize(target) > MAX_FILE_BYTES:
                raise PatchError(f"file too large: {fp.path!r}")
            with open(target, encoding="utf-8", newline="") as fh:
                old_lines = fh.read().replace("\r\n", "\n").split("\n")
            if old_lines and old_lines[-1] == "":
                old_lines.pop()
        new_lines, added = _apply_hunks(old_lines, fp)
        text = "\n".join(new_lines) + "\n"
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise PatchError(f"patched file too large: {fp.path!r}")
        pending[target] = text
        added_map.setdefault(fp.path, []).extend(added)
    for target, text in pending.items():
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    return {"files": [p.path for p in patches], "added_lines": added_map}


def copy_project(src: str, dest: str) -> str:
    """Copy a fixture project into ``dest`` (created). Symlinks are not followed."""
    src_real = os.path.realpath(src)
    if not os.path.isdir(src_real):
        raise PatchError("project directory not found")
    for dirpath, dirnames, filenames in os.walk(src_real):
        for name in dirnames + filenames:
            if os.path.islink(os.path.join(dirpath, name)):
                raise PatchError("symlink inside project rejected")
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(src_real, dest, symlinks=False,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))
    return dest


def check_test_source(source: str) -> str | None:
    """Return a rejection reason for unsafe generated test code, else None."""
    if len(source.encode("utf-8", "replace")) > 32 * 1024:
        return "generated test too large"
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return f"generated test has a syntax error: {exc.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in _FORBIDDEN_IMPORTS:
                    return f"forbidden import: {a.name}"
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in _FORBIDDEN_IMPORTS:
                return f"forbidden import: {node.module}"
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in _FORBIDDEN_CALLS:
                return f"forbidden call: {f.id}"
        elif isinstance(node, ast.Attribute) and node.attr in _FORBIDDEN_ATTRS:
            return f"forbidden attribute: {node.attr}"
    return None


def scrubbed_env(extra: dict | None = None) -> dict:
    """Allow-list environment for the child. Never includes secrets."""
    env = {k: os.environ[k] for k in _ENV_ALLOW if k in os.environ}
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "NO_PROXY": "*",
        "HTTP_PROXY": "http://127.0.0.1:9",
        "HTTPS_PROXY": "http://127.0.0.1:9",
    })
    if extra:
        env.update(extra)
    return env


_PLUGIN_SRC = '''"""BatonGate sandbox pytest plugin: line tracer + network block."""
import json, os, socket, sys

_targets = {}
_hits = {}


def _block(*a, **k):
    raise OSError("network disabled in BatonGate sandbox")


def pytest_sessionstart(session):
    socket.socket.connect = _block
    socket.socket.connect_ex = _block
    socket.create_connection = _block
    socket.getaddrinfo = _block
    raw = os.environ.get("BG_TRACE_TARGETS")
    if not raw:
        return
    for path, lines in json.loads(raw).items():
        real = os.path.normcase(os.path.realpath(path))
        _targets[real] = set(lines)
        _hits[real] = set()

    _real = {}

    def resolve(name):
        # realpath is slow (about 10 s per run on Windows if called for every frame)
        real = _real.get(name)
        if real is None:
            real = _real[name] = os.path.normcase(os.path.realpath(name))
        return real

    def local(frame, event, arg):
        if event == "line":
            _hits[resolve(frame.f_code.co_filename)].add(frame.f_lineno)
        return local

    def glob(frame, event, arg):
        if resolve(frame.f_code.co_filename) in _targets:
            return local
        return None

    sys.settrace(glob)


def pytest_sessionfinish(session, exitstatus):
    sys.settrace(None)
    out = os.environ.get("BG_TRACE_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({p: sorted(h) for p, h in _hits.items()}, fh)
'''


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=10)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_pytest(project_dir: str, args: list[str], plugin_dir: str,
               timeout_s: int = PYTEST_TIMEOUT_S, trace_targets: dict | None = None,
               trace_out: str | None = None) -> dict:
    """Run ``python -m pytest`` in ``project_dir`` with a scrubbed env.

    Returns {exit_code, timed_out, passed, failed, tail, hits}. exit_code is
    None on timeout. ``hits`` maps traced path -> executed line numbers.
    """
    os.makedirs(plugin_dir, exist_ok=True)
    with open(os.path.join(plugin_dir, "bg_sandbox_plugin.py"), "w", encoding="utf-8") as fh:
        fh.write(_PLUGIN_SRC)
    extra = {"PYTHONPATH": os.pathsep.join([plugin_dir, project_dir])}
    if trace_targets is not None and trace_out:
        extra["BG_TRACE_TARGETS"] = json.dumps(trace_targets)
        extra["BG_TRACE_OUT"] = trace_out
    cmd = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "bg_sandbox_plugin",
           "-p", "no:cacheprovider", "--rootdir", project_dir, *args]
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, cwd=project_dir, env=scrubbed_env(extra),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=flags)
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc)
        try:
            out, _ = proc.communicate(timeout=10)
        except Exception:
            out = ""
    out = out or ""
    passed = sum(int(n) for n in re.findall(r"(\d+) passed", out))
    failed = sum(int(n) for n in re.findall(r"(\d+) (?:failed|error)", out))
    hits: dict = {}
    if trace_out and os.path.isfile(trace_out):
        try:
            with open(trace_out, encoding="utf-8") as fh:
                hits = json.load(fh)
        except Exception:
            hits = {}
    return {"exit_code": None if timed_out else proc.returncode, "timed_out": timed_out,
            "passed": passed, "failed": failed, "tail": out[-TAIL_CHARS:], "hits": hits}


def executable_lines(source: str) -> set[int]:
    """Line numbers that carry executable bytecode (docstrings/comments excluded)."""
    code = compile(source, "<patched>", "exec")
    lines: set[int] = set()
    stack = [code]
    while stack:
        c = stack.pop()
        lines.update(ln for _s, _e, ln in c.co_lines() if ln)
        stack.extend(k for k in c.co_consts if hasattr(k, "co_lines"))
    return lines


def changed_functions(source: str, added: list[int]) -> list[dict]:
    """Functions in ``source`` whose line span contains an added line."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    added_set = set(added)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            span = set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
            hit = sorted(span & added_set)
            if hit:
                found.append({"name": node.name, "start": node.lineno,
                              "end": node.end_lineno, "added": hit})
    return found


def make_workdir(sandbox_dir: str | None) -> str:
    if sandbox_dir:
        os.makedirs(sandbox_dir, exist_ok=True)
        return os.path.realpath(sandbox_dir)
    return tempfile.mkdtemp(prefix="batongate_sbx_")
