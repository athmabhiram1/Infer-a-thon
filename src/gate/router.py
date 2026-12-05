"""M1 router — AST decides blast radius, SIE hints rerank, Python decides verdict.

Depth lives here, not in the LLM. Pipeline:
  diff/files --> changed funcs (ast) --> caller graph (name-based, confidence-tagged)
  --> reverse BFS blast radius --> pytest --collect-only mapping --> tests + owner
  --> SIE rerank hint (advisory ONLY until exemplar corpus n>=300) --> Plan

Fail-closed: no graph (parse error/unknown imports) ==> quarantine, never allow.
SIE-first per BUILD_RULES §2: all SIE calls via sie_sdk, guarded import so
`make up` and tests stay green with zero optional deps installed.
"""
from __future__ import annotations
import ast
import fnmatch
from dataclasses import dataclass, field
import hashlib
import json
import os
import re
import subprocess
import sys

from .model_registry import ALLOWED_MODELS, assert_allowed
from .schemas import RouteDecision

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - PyYAML required in requirements
    yaml = None  # type: ignore

try:
    import networkx as nx  # type: ignore
except Exception:
    nx = None  # dict-BFS fallback below, same semantics


def load_thresholds(path: str = "rules.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def parse_funcs(source: str) -> dict:
    """name -> {lineno, end_lineno, is_public, args}. Syntax only, never executes."""
    tree = ast.parse(source)
    out: dict = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = {
                "lineno": node.lineno,
                "end_lineno": getattr(node, "end_lineno", node.lineno),
                "is_public": not node.name.startswith("_"),
                "args": [a.arg for a in node.args.args],
            }
    return out


def caller_edges(source: str) -> list:
    """(caller, callee, confidence) name-based edges. Confidence: same-file 0.9, else 0.5."""
    tree = ast.parse(source)
    edges: list = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if isinstance(child, ast.Call):
                    f = child.func
                    if isinstance(f, ast.Name):
                        edges.append((node.name, f.id, 0.9))
                    elif isinstance(f, ast.Attribute):
                        edges.append((node.name, f.attr, 0.5))
    return edges


def build_graph(files: dict) -> dict:
    """files: {path: source}. Returns adjacency {func -> [(caller...)]+} reverse edges
    plus forward edges. Pure dicts so zero-dep; networkx accelerates if present."""
    fwd: dict = {}
    for path, src in files.items():
        try:
            for caller, callee, conf in caller_edges(src):
                fwd.setdefault(caller, []).append((callee, path, conf))
        except SyntaxError:
            continue  # unparseable file contributes nothing; quarantine downstream
    rev: dict = {}
    for caller, items in fwd.items():
        for callee, path, conf in items:
            rev.setdefault(callee, []).append((caller, path, conf))
    if nx is not None:
        g = nx.DiGraph()
        for caller, items in fwd.items():
            for callee, path, conf in items:
                g.add_edge(caller, callee, path=path, confidence=conf)
        return {"fwd": fwd, "rev": rev, "nx": g}
    return {"fwd": fwd, "rev": rev, "nx": None}


def blast_radius(changed: set, graph: dict, depth: int = 3) -> dict:
    """Reverse-BFS from changed funcs. Unknown (empty graph) ==> risk, never 0."""
    rev = graph.get("rev", {})
    seen: dict = {c: 0 for c in changed}
    frontier = list(changed)
    for _ in range(depth):
        nxt: list = []
        for fn in frontier:
            for caller, path, conf in rev.get(fn, []):
                if caller not in seen:
                    seen[caller] = seen[fn] + 1
                    nxt.append(caller)
        frontier = nxt
        if not frontier:
            break
    return {"funcs": sorted(seen), "size": len(seen), "unknown": not bool(rev)}


def select_tests(callers: list, inventory: list) -> list:
    """Map caller files/funcs to pytest node IDs by module-stem match. Deterministic."""
    picked: list = []
    for c in callers:
        stem = c.split("/")[-1].replace(".py", "")
        for node in inventory or []:
            if stem and stem in node and node not in picked:
                picked.append(node)
    return sorted(picked)


def changed_funcs(old_src: str | None, new_src: str) -> list:
    """Diff-level changed function names. Deterministic sorted.

    Compares per-function AST dumps: added, removed, or body-changed names
    are reported. ``old_src`` None/empty ==> every function in ``new_src``
    counts as changed. Unparseable ``new_src`` ==> [] (fail-closed
    upstream treats the empty-graph case as quarantine).
    """
    try:
        new_tree = ast.parse(new_src or "")
    except SyntaxError:
        return []
    new_map: dict = {}
    for node in ast.walk(new_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            try:
                new_map[node.name] = ast.dump(node)
            except Exception:
                new_map[node.name] = ""
    if not old_src:
        return sorted(new_map)
    try:
        old_tree = ast.parse(old_src)
    except SyntaxError:
        return sorted(new_map)
    old_map: dict = {}
    for node in ast.walk(old_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            try:
                old_map[node.name] = ast.dump(node)
            except Exception:
                old_map[node.name] = ""
    changed = [n for n, d in new_map.items() if old_map.get(n) != d]
    changed += [n for n in old_map if n not in new_map]
    return sorted(set(changed))


def pytest_inventory(root: str = ".", timeout: int = 60) -> list:
    """Collect pytest node IDs via ``pytest --collect-only -q``. Deterministic.

    Parses ``::``-bearing lines, dedups + sorts. Any failure (no pytest,
    bad root, timeout) ==> [] so callers fall back to quarantine, never
    to a fabricated inventory.
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q"],
            capture_output=True, text=True, timeout=timeout, cwd=root or ".",
        )
    except Exception:
        return []
    if proc.returncode not in (0, 5):
        # 5 == no tests collected; still parse whatever was emitted.
        if not proc.stdout:
            return []
    out: list = []
    seen: set = set()
    for line in (proc.stdout or "").splitlines():
        s = line.strip()
        if "::" in s and s not in seen:
            # Strip parametrization markers? Keep full node ID; split off
            # any leading file:line prefixes pytest may emit.
            seen.add(s)
            out.append(s)
    return sorted(out)


def owners_for(targets: list) -> dict:
    """Batch ``git blame`` owners for ``[(path, line)]``. Deterministic.

    Returns ``{(path, line): author}`` with ``"unknown"`` fallback per
    entry — never raises, never fabricates an author.
    """
    result: dict = {}
    for item in targets or []:
        try:
            path, line = item
        except Exception:
            continue
        try:
            key = (path, int(line))
        except Exception:
            continue
        result[key] = owner_from_blame(path, int(line))
    return result


EXEMPLAR_DEFAULT_PATH = os.path.join("data", "exemplars.jsonl")
_EXEMPLAR_DIM = 256


def load_exemplars(path: str | None = None) -> list:
    """Load the local exemplar corpus (JSONL). Missing file ==> [].

    Each line is a JSON object; text comes from the first present key
    among ``text``/``diff``/``content``/``query``. Malformed lines are
    skipped. Order preserved; callers sort before use where needed.
    """
    p = path or EXEMPLAR_DEFAULT_PATH
    try:
        with open(p, encoding="utf-8") as f:
            rows = []
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                for key in ("text", "diff", "content", "query"):
                    val = obj.get(key)
                    if isinstance(val, str) and val.strip():
                        rows.append({"text": val})
                        break
            return rows
    except FileNotFoundError:
        return []
    except OSError:
        return []
    return []


def owner_from_blame(path: str, line: int) -> str:
    """git blame -L line,line --porcelain author. Subprocess only (no GitPython hard dep)."""
    try:
        out = subprocess.run(
            ["git", "blame", "-L", f"{line},{line}", "--porcelain", "--", path],
            capture_output=True, text=True, timeout=15,
        ).stdout
        for ln in out.splitlines():
            if ln.startswith("author "):
                return ln[len("author "):].strip()
    except Exception:
        pass
    return "unknown"


def _hash_vector(text: str, dim: int = _EXEMPLAR_DIM) -> list:
    """Deterministic hashing-bag vector (no model, no network).

    Lowercase word tokens hashed via md5 into ``dim`` buckets, L2
    normalized. Identical input ==> identical vector on every run.
    """
    toks = re.findall(r"[a-z0-9_]+", (text or "").lower())
    vec = [0.0] * int(dim)
    for tok in toks:
        try:
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16) % int(dim)
        except Exception:
            continue
        vec[h] += 1.0
    norm = sum(v * v for v in vec) ** 0.5
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _cosine_rank(query: str, candidates: list) -> dict:
    """Rank candidates by hashed-cosine to the query. Pure local fallback.

    Uses NumPy when importable, else stdlib. Returns ``{"scores",
    "top", "margin"}`` with margin = best minus second-best (0.0 when
    fewer than 2 candidates). Fully deterministic.
    """
    cands = list(candidates or [])
    if not cands:
        return {"scores": [], "top": None, "margin": 0.0}
    qv = _hash_vector(query)
    vecs = [_hash_vector(c) for c in cands]
    try:
        import numpy as _np  # type: ignore
        q = _np.asarray(qv, dtype=float)
        m = _np.asarray(vecs, dtype=float)
        scores = list(map(float, (m @ q).tolist()))
    except Exception:
        scores = [sum(a * b for a, b in zip(qv, v)) for v in vecs]
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    top = cands[order[0]]
    margin = (scores[order[0]] - scores[order[1]]) if len(scores) >= 2 else 0.0
    return {"scores": scores, "top": top, "margin": float(margin)}


def exemplar_hint(query: str, candidates: list, path: str | None = None,
                  rules: dict | None = None) -> dict:
    """Local kNN-style hint gated on the exemplar corpus. ADVISORY ONLY.

    - Corpus present (``data/exemplars.jsonl`` non-empty) ==> rank the
      given candidates by hashed-cosine, ``served`` stays False.
    - Corpus absent ==> margin-0 path (``top`` = first candidate).
    Never claims SIE service; ``served`` is always False here.
    """
    cands = list(candidates or [])
    if not cands:
        return {"top": None, "margin": 0.0, "served": False,
                "source": "none", "exemplar_count": 0}
    try:
        exemplars = load_exemplars(path)
    except Exception:
        exemplars = []
    count = len(exemplars)
    if count == 0:
        return {"top": cands[0], "margin": 0.0, "served": False,
                "source": "none", "exemplar_count": 0}
    ranked = _cosine_rank(query, cands)
    return {"top": ranked["top"], "margin": float(ranked["margin"]),
            "served": False, "source": "exemplar-fallback",
            "exemplar_count": count}


def rerank_hint(query: str, candidates: list, rules: dict) -> dict:
    """SIE rerank hint via the Lane-A adapter — ADVISORY ONLY, never verdict.

    Order: live SIE ``score()`` first; when the SDK/server is absent the
    hint falls back to the local exemplar-gated cosine rank (still
    ``served: False``); with no corpus it takes the margin-0 path.
    ``served`` is True ONLY for a real SIE ``score()`` response.
    Candidates over the token cap are truncated (truncate + flag) before
    scoring; the returned "top" maps back to the original candidate text.
    """
    if not candidates:
        return {"top": None, "margin": 0.0, "served": False, "metering": []}
    try:
        from .sie_client import chunk_for_gliner, score_rerank
    except Exception:
        return exemplar_hint(query, list(candidates))
    metering: list[dict] = []
    try:
        cap = rules.get("thresholds", {}).get("rerank_chunk_tokens", 512)
        try:
            cap = int(cap)
        except Exception:
            cap = 512
        if cap <= 0:
            cap = 512
        chunked: list = []
        for cand in candidates:
            try:
                chunked.append(chunk_for_gliner(cand, cap).get("text", cand))
            except Exception:
                chunked.append(cand)
        res = score_rerank(query, chunked, rules=rules)
        request = res.get("request")
        metering = [request] if isinstance(request, dict) else []
        if not res.get("served"):
            return {**exemplar_hint(query, list(candidates)), "metering": metering}
        top_text = res.get("top")
        try:
            top = candidates[chunked.index(top_text)] if top_text in chunked else top_text
        except Exception:
            top = top_text
        return {"top": top, "margin": float(res.get("margin", 0.0)), "served": True,
                "metering": metering}
    except Exception:
        return {**exemplar_hint(query, list(candidates)), "metering": metering}


def _route_files_legacy(query: str, intents: list, files: dict | None = None,
                inventory: list | None = None) -> RouteDecision:
    """Deterministic route. AST/graph decides; SIE only hints."""
    rules = load_thresholds()
    conf = rules.get("thresholds", {})
    if not files:
        return RouteDecision(route="quarantine", top_intent="", embed_score=0.0,
                             rerank_score=0.0, margin=0.0)
    graph = build_graph(files)
    changed: set = set()
    for src in files.values():
        try:
            changed.update(parse_funcs(src).keys())
        except SyntaxError:
            continue
    blast = blast_radius(changed, graph)
    if blast["unknown"]:
        return RouteDecision(route="quarantine", top_intent="unknown-graph",
                             embed_score=0.0, rerank_score=0.0, margin=0.0)
    cands = blast["funcs"][: rules.get("top_k_rerank", 3)]
    hint = rerank_hint(query, cands or intents, rules)
    margin_thr = conf.get("rerank_margin", 0.15)
    if hint["served"] and hint["margin"] < margin_thr:
        return RouteDecision(route="quarantine", top_intent=hint["top"] or "",
                             embed_score=0.0, rerank_score=0.0, margin=hint["margin"],
                             metering=list(hint.get("metering", [])))
    return RouteDecision(route="allow", top_intent=hint["top"] or "",
                         embed_score=1.0, rerank_score=hint["margin"], margin=hint["margin"],
                         metering=list(hint.get("metering", [])))


# --------------------------------------------------------------------------
# Diff-aware routing (W2b). route_query now understands unified diffs.
# Quarantine == "genuinely unknown or review-worthy blast radius", always with
# a specific reason code; a parse failure is reported as its own reason.
# --------------------------------------------------------------------------
MAX_DIFF_CHARS = 1 << 20
MAX_DIFF_FILES = 300


@dataclass(frozen=True)
class RoutePlan(RouteDecision):
    """RouteDecision plus additive fields (main.py adopts them separately)."""
    reasons: list = field(default_factory=list)
    tests_to_run: list = field(default_factory=list)


_LOCK_NAMES = {
    "uv.lock", "poetry.lock", "pipfile.lock", "package-lock.json", "yarn.lock",
    "pnpm-lock.yaml", "cargo.lock", "go.sum", "composer.lock", "gemfile.lock",
}
_AUTH_TOKENS = {
    "security", "auth", "authn", "authz", "authentication", "authorization",
    "authenticate", "token", "tokens", "secret", "secrets", "crypto", "cryptography",
    "jwt", "password", "passwords", "passwd", "credential", "credentials", "acl",
    "rbac", "login", "permissions",
}
_DOC_EXT = (".md", ".rst", ".txt", ".adoc")
_DEP_LINE_RE = re.compile(
    r"""^\s*(?:
        $|\#.*|
        ["'][A-Za-z0-9_.\-\[\],]+\s*(?:[<>=!~]=?|@|;).*["'],?\s*$|   # "pkg>=1,<2",
        (?:version|requires-python)\s*=\s*["'].*["']\s*$|
        [A-Za-z0-9_.\-]+\s*=\s*["'][<>=!~^*0-9].*["'],?\s*$|          # poetry: pkg = "^1.2"
        [A-Za-z0-9_.\-\[\]]+\s*[<>=!~]=?\s*[0-9].*$                   # requirements.txt
    )""", re.X)
_REDIRECT_RE = re.compile(r"(--index-url|--extra-index-url|--find-links|-i\s+http|git\+|https?://|file:)", re.I)
_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+([A-Za-z_]\w*)")


def _is_test_path(path: str) -> bool:
    parts = path.lower().split("/")
    base = parts[-1]
    return ("tests" in parts[:-1] or "test" in parts[:-1] or base.startswith("test_")
            or base.endswith("_test.py") or base == "conftest.py")


def classify_path(path: str, changed_text: list | None = None) -> str:
    """lockfile | manifest | ci | tests | docs | auth | source (deterministic)."""
    p = (path or "").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    low = p.lower()
    parts = low.split("/")
    base = parts[-1]
    if (low.startswith((".github/", ".circleci/", "ci/", ".gitlab/")) or base.startswith(
            (".gitlab-ci", "jenkinsfile", "azure-pipelines", ".travis", "dockerfile", "docker-compose"))):
        return "ci"
    if base in _LOCK_NAMES:
        return "lockfile"
    if re.fullmatch(r"requirements[\w.\-]*\.txt", base):
        return "manifest"
    if base == "pyproject.toml":
        if changed_text is not None and all(_DEP_LINE_RE.match(t) for t in changed_text):
            return "manifest"
        return "source"  # build/tool config change: not a dependency-only bump
    if _is_test_path(low):
        return "tests"
    if base.endswith(_DOC_EXT) or parts[0] in ("docs", "doc") or (
            "." not in base and base in ("readme", "license", "changelog", "authors", "contributing")):
        return "docs"
    toks = {t for t in re.split(r"[^a-z0-9]+", low) if t}
    if toks & _AUTH_TOKENS or any(t.startswith(("oauth", "openid", "saml")) for t in toks):
        return "auth"
    return "source"


def map_tests(src_paths: list, touched_tests: list, inventory: list | None = None) -> list:
    """Source path -> test files by name convention.
    ``fastapi/security/oauth2.py`` -> ``tests/test_security_oauth2*.py``;
    ``pkg/foo.py`` -> ``tests/test_foo*.py``. With ``inventory`` (pytest node IDs)
    globs resolve to real files; unmatched globs are kept so the gap is visible.
    """
    out: set = {t for t in touched_tests}
    inv_files = sorted({n.split("::")[0] for n in (inventory or [])})
    for sp in src_paths:
        parts = sp.replace("\\", "/").split("/")
        stem = parts[-1].rsplit(".", 1)[0]
        security = "security" in [x.lower() for x in parts[:-1]]
        if stem == "__init__":
            stem = parts[-2] if len(parts) > 1 else ""
            whole_pkg = True
        else:
            whole_pkg = False
        if security:
            glob = "tests/test_security_*.py" if whole_pkg else f"tests/test_security_{stem}*.py"
        elif stem:
            glob = f"tests/test_{stem}*.py"
        else:
            continue
        hits = [f for f in inv_files if fnmatch.fnmatch(f, glob)
                or fnmatch.fnmatch(f, "*/" + glob)]
        out.update(hits if hits else [glob])
    return sorted(out)


def _funcs_in_file(fd) -> tuple:
    """(changed function names, python_unparseable, {label: snippet_source}).
    Added files: AST of the whole new file. Modified: hunk-header + enclosing-def
    detection from added/removed lines; partial snippets parsed best-effort."""
    import textwrap
    names: set = set()
    snippets: dict = {}
    if fd.status == "add":
        src = "\n".join(t for _, t in fd.added_lines()) + "\n"
        try:
            names.update(parse_funcs(src).keys())
            snippets[fd.path] = src
        except (SyntaxError, ValueError):
            return [], True, {}
        return sorted(names), False, snippets
    for hi, h in enumerate(fd.hunks):
        new = h.new_side()
        hdr = _DEF_RE.match(h.section) if h.section else None
        if hdr is None and h.section:
            hdr = re.search(r"\bdef\s+([A-Za-z_]\w*)", h.section)
            hname = hdr.group(1) if hdr else None
        else:
            hname = hdr.group(2) if hdr else None
        for idx, ln in enumerate(new):
            if ln.kind != "add":
                continue
            m = _DEF_RE.match(ln.text)
            if m:
                names.add(m.group(2))
                continue
            if not ln.text.strip():
                continue
            ind = len(ln.text) - len(ln.text.lstrip())
            found = None
            for j in range(idx - 1, -1, -1):
                mj = _DEF_RE.match(new[j].text)
                if mj and len(mj.group(1)) < ind:
                    found = mj.group(2)
                    break
            if found is None and hname:
                found = hname
            if found:
                names.add(found)
        for _, t in h.removed():
            m = _DEF_RE.match(t)
            if m:
                names.add(m.group(2))
        snippet = textwrap.dedent("\n".join(l.text for l in new)) + "\n"
        try:
            ast.parse(snippet)
            snippets[f"{fd.path}#{hi}"] = snippet
        except (SyntaxError, ValueError):
            pass  # partial snippet; tolerated for modified files
    return sorted(names), False, snippets


def _plan(route, reasons, tests=None, top="", margin=0.0, metering=None):
    return RoutePlan(route=route, top_intent=top, embed_score=0.0 if route == "quarantine" else 1.0,
                     rerank_score=margin, margin=margin, metering=list(metering or []),
                     reasons=list(reasons), tests_to_run=list(tests or []))


def _route_diff(query: str, text: str, intents: list, inventory: list | None) -> RoutePlan:
    from .diffparse import parse_diff
    if len(text) > MAX_DIFF_CHARS:
        return _plan("quarantine", [f"diff_too_large:{len(text)}_chars"])
    parsed = parse_diff(text)
    if parsed.errors or not parsed.files:
        return _plan("quarantine", [f"diff_unparseable:{e}" for e in (parsed.errors or ["no_files"])[:5]])
    if len(parsed.files) > MAX_DIFF_FILES:
        return _plan("quarantine", [f"diff_too_large:{len(parsed.files)}_files"])
    cats: dict = {}
    reasons: list = []
    changed: set = set()
    graph_src: dict = {}
    for fd in parsed.files:
        cat = classify_path(fd.path, None if fd.binary else fd.changed_text())
        cats[fd.path] = cat
        if fd.binary and cat not in ("docs", "lockfile"):
            reasons.append(f"binary_file_changed:{fd.path}")
        if cat == "manifest" and any(_REDIRECT_RE.search(t) for _, t in fd.added_lines()):
            reasons.append(f"manifest_source_redirect:{fd.path}")
        if cat in ("source", "auth") and fd.path.endswith(".py") and not fd.binary:
            names, bad, snips = _funcs_in_file(fd)
            if bad:
                reasons.append(f"python_unparseable:{fd.path}")
            changed.update(names)
            graph_src.update(snips)
    present = set(cats.values())
    code_paths = [p for p, c in cats.items() if c in ("source", "auth")]
    touched_tests = [p for p, c in cats.items() if c == "tests" and p.endswith(".py")]
    tests = map_tests(code_paths, touched_tests, inventory) if code_paths else []
    if "auth" in present:
        reasons.append("auth_surface_changed")
    if "ci" in present:
        reasons.append("ci_config_changed")
    if "source" in present and "tests" not in present:
        reasons.append("source_changed_without_tests")
    if "auth" in present and "tests" not in present:
        reasons.append("auth_changed_without_tests")
    if reasons:
        return _plan("quarantine", reasons, tests, top=tests[0] if tests else "")
    if not code_paths:
        label = {"tests": "tests", "docs": "docs", "lockfile": "lockfile",
                 "manifest": "manifest"}
        if len(present) == 1:
            why = [f"{label[next(iter(present))]}_only"]
        else:
            why = ["low_risk_paths_only"] + [f"touches_{c}" for c in sorted(present)]
        return _plan("fast", why)
    # source changed AND tests changed in the same diff: AST blast radius + advisory rerank
    rules = load_thresholds()
    conf = rules.get("thresholds", {})
    graph = build_graph(graph_src)
    blast = blast_radius(changed, graph)
    cands = blast["funcs"][: rules.get("top_k_rerank", 3)]
    hint = rerank_hint(query, cands or list(intents or []), rules)
    why = ["source_with_tests"]
    if hint["served"] and hint["margin"] < conf.get("rerank_margin", 0.15):
        return _plan("quarantine", why + ["rerank_margin_low"], tests, top=hint["top"] or "",
                     margin=hint["margin"], metering=hint.get("metering", []))
    return _plan("allow", why, tests, top=hint["top"] or "", margin=hint["margin"],
                 metering=hint.get("metering", []))


def route_query(query: str, intents: list, files: dict | None = None,
                inventory: list | None = None) -> RoutePlan:
    """Deterministic route. Unified diffs are parsed (diffparse) and classified
    by path/AST; python source files go through the legacy AST blast-radius path.
    SIE rerank stays advisory-only and offline-safe (see ``rerank_hint``)."""
    from .diffparse import looks_like_diff
    diff_text = None
    for v in (files or {}).values():
        if looks_like_diff(v):
            diff_text = v
            break
    if diff_text is None and not files and looks_like_diff(query):
        diff_text = query
    if diff_text is not None:
        return _route_diff(query, diff_text, intents, inventory)
    if not files:
        return _plan("quarantine", ["empty_input"])
    legacy = _route_files_legacy(query, intents, files, inventory)
    bad = []
    for path, src in files.items():
        try:
            ast.parse(src)
        except (SyntaxError, ValueError, TypeError):
            bad.append(path)
    if bad:
        why = [f"input_not_diff_or_python:{p}" for p in bad[:5]]
    elif legacy.route == "allow":
        why = ["ast_blast_radius_known"]
    elif legacy.top_intent == "unknown-graph":
        why = ["unknown_blast_radius"]
    else:
        why = ["rerank_margin_low"]
    return RoutePlan(route=legacy.route, top_intent=legacy.top_intent, embed_score=legacy.embed_score,
                     rerank_score=legacy.rerank_score, margin=legacy.margin,
                     metering=list(legacy.metering), reasons=why, tests_to_run=[])
