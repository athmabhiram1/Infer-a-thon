"""Unified-diff parser (stdlib only). Pure text processing: never executes input.

Format reference: GNU diffutils manual, "Unified Format" and "Detailed Unified"
(https://www.gnu.org/software/diffutils/manual/html_node/Detailed-Unified.html)
plus git's extended headers (``diff --git``, ``new file mode``, ``rename from/to``,
``Binary files ... differ``, ``GIT binary patch``).

Contract: ``parse_diff`` NEVER raises. Anything it cannot make sense of is
reported in ``DiffParse.errors`` (list of ``code:detail`` strings) so the router
can quarantine for a concrete reason instead of "we failed to parse".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DEV_NULL = "/dev/null"
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")
_GIT_HDR_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")


@dataclass
class Line:
    kind: str  # "ctx" | "add" | "del"
    text: str
    old_no: int | None
    new_no: int | None
    no_newline: bool = False  # followed by "\ No newline at end of file"


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    section: str = ""  # text after the closing @@ (git puts the enclosing def here)
    lines: list = field(default_factory=list)

    def added(self) -> list:
        return [(ln.new_no, ln.text) for ln in self.lines if ln.kind == "add"]

    def removed(self) -> list:
        return [(ln.old_no, ln.text) for ln in self.lines if ln.kind == "del"]

    def new_side(self) -> list:
        """Lines present after the change (context + added), in order."""
        return [ln for ln in self.lines if ln.kind in ("ctx", "add")]


@dataclass
class FileDiff:
    old_path: str | None = None
    new_path: str | None = None
    status: str = "modify"  # add | modify | delete | rename
    binary: bool = False
    hunks: list = field(default_factory=list)
    similarity: int | None = None

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""

    def added_lines(self) -> list:
        return [x for h in self.hunks for x in h.added()]

    def removed_lines(self) -> list:
        return [x for h in self.hunks for x in h.removed()]

    def changed_text(self) -> list:
        """All added and removed line texts (for content heuristics)."""
        return [t for _, t in self.added_lines()] + [t for _, t in self.removed_lines()]


@dataclass
class DiffParse:
    files: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.files)


def _clean_path(raw: str) -> str | None:
    """Strip git ``a/``/``b/`` prefixes, trailing timestamp (tab), and quotes."""
    p = raw.split("\t", 1)[0].rstrip()
    if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
        p = p[1:-1]
    if p == DEV_NULL:
        return None
    if p.startswith(("a/", "b/")):
        p = p[2:]
    return p


def _finalize(f: FileDiff) -> None:
    if f.old_path is None and f.new_path is not None and f.status != "rename":
        f.status = "add"
    elif f.new_path is None and f.old_path is not None:
        f.status = "delete"
    elif f.status not in ("add", "delete") and f.old_path and f.new_path and f.old_path != f.new_path:
        f.status = "rename"


def parse_diff(text) -> DiffParse:
    """Parse unified diff text. Never raises; malformed input => ``errors``."""
    res = DiffParse()
    try:
        _parse(text, res)
    except Exception as exc:  # defensive: parser bug must not crash the gate
        res.errors.append(f"parser_internal_error:{type(exc).__name__}")
    return res


def _parse(text, res: DiffParse) -> None:
    if not isinstance(text, str):
        res.errors.append("not_text")
        return
    if "\x00" in text:
        res.errors.append("nul_byte_in_diff")
        return
    if not text.strip():
        res.errors.append("empty_diff")
        return
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    cur: FileDiff | None = None
    i, n = 0, len(lines)
    in_binary_patch = False

    def close() -> None:
        nonlocal cur
        if cur is not None:
            _finalize(cur)
            res.files.append(cur)
        cur = None

    while i < n:
        ln = lines[i]
        if ln.startswith("diff --git "):
            close()
            in_binary_patch = False
            cur = FileDiff()
            m = _GIT_HDR_RE.match(ln)
            if m:
                cur.old_path, cur.new_path = m.group(1), m.group(2)
            else:
                res.errors.append(f"bad_git_header:line {i + 1}")
                cur.old_path = cur.new_path = None
            i += 1
            continue
        if in_binary_patch:
            i += 1
            continue
        if ln.startswith("--- ") and i + 1 < n and lines[i + 1].startswith("+++ "):
            if cur is None or cur.hunks or getattr(cur, "_seen_minus", False):
                close()
                cur = FileDiff()
            cur._seen_minus = True  # type: ignore[attr-defined]
            cur.old_path = _clean_path(ln[4:])
            cur.new_path = _clean_path(lines[i + 1][4:])
            i += 2
            continue
        if ln.startswith("@@@"):
            res.errors.append(f"combined_diff_unsupported:line {i + 1}")
            i += 1
            continue
        if ln.startswith("@@ "):
            m = _HUNK_RE.match(ln)
            if not m or cur is None:
                res.errors.append(
                    f"{'bad_hunk_header' if cur is not None else 'hunk_without_file'}:line {i + 1}")
                i += 1
                continue
            ol = int(m.group(2)) if m.group(2) is not None else 1
            nl = int(m.group(4)) if m.group(4) is not None else 1
            h = Hunk(int(m.group(1)), ol, int(m.group(3)), nl, m.group(5).strip())
            i += 1
            o_no, n_no = h.old_start, h.new_start
            o_left, n_left = ol, nl
            while i < n and (o_left > 0 or n_left > 0 or lines[i].startswith("\\")):
                b = lines[i]
                if b.startswith("\\"):
                    if h.lines:
                        h.lines[-1].no_newline = True
                    i += 1
                    continue
                tag, body = (b[:1], b[1:])
                if b == "":  # some tools strip the single space of a blank context line
                    tag, body = " ", ""
                if tag == " " and o_left > 0 and n_left > 0:
                    h.lines.append(Line("ctx", body, o_no, n_no))
                    o_no += 1; n_no += 1; o_left -= 1; n_left -= 1
                elif tag == "-" and o_left > 0:
                    h.lines.append(Line("del", body, o_no, None))
                    o_no += 1; o_left -= 1
                elif tag == "+" and n_left > 0:
                    h.lines.append(Line("add", body, None, n_no))
                    n_no += 1; n_left -= 1
                else:
                    break
                i += 1
            if o_left > 0 or n_left > 0:
                res.errors.append(
                    f"hunk_truncated:{cur.path or '?'}@{h.old_start} (missing {o_left} old/{n_left} new)")
            cur.hunks.append(h)
            continue
        if cur is not None:
            if ln.startswith("new file mode"):
                cur.old_path = None
            elif ln.startswith("deleted file mode"):
                cur.new_path = None
            elif ln.startswith("rename from "):
                cur.old_path = _clean_path(ln[12:]); cur.status = "rename"
            elif ln.startswith("rename to "):
                cur.new_path = _clean_path(ln[10:]); cur.status = "rename"
            elif ln.startswith("similarity index "):
                try:
                    cur.similarity = int(ln.split()[-1].rstrip("%"))
                except ValueError:
                    pass
            elif ln.startswith("GIT binary patch"):
                cur.binary = True
                in_binary_patch = True
            elif ln.startswith("Binary files ") and ln.rstrip().endswith(" differ"):
                cur.binary = True
        i += 1
    close()
    if not res.files:
        res.errors.append("no_file_headers")
    for f in res.files:
        if not f.path:
            res.errors.append("file_without_path")
        elif not f.hunks and not f.binary and f.status in ("modify", "add", "delete") \
                and getattr(f, "_seen_minus", False):
            res.errors.append(f"file_without_hunks:{f.path}")


def looks_like_diff(text) -> bool:
    """Cheap sniff: does this text carry unified-diff structure?"""
    if not isinstance(text, str):
        return False
    return bool(re.search(r"^(diff --git |@@ -\d|--- \S.*\n\+\+\+ \S)", text, re.M))
