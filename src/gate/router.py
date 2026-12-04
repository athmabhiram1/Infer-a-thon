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


def route_query(query: str, intents: list, files: dict | None = None,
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
