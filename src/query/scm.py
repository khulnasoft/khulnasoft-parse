"""Execute the repository's tree-sitter ``.scm`` tag queries in Python.

The ``queries/`` directory holds per-language query files consumed by the Go
``parse`` binary (``-use_tags_query -tags_query_dir queries``). This module
compiles the same corpus with the ``tree_sitter`` Python bindings so the
Python engine can produce equivalent tag output without the external binary.

Predicate handling
------------------
The binding evaluates the standard predicates (``#eq?``, ``#not-eq?``,
``#match?``, ``#not-match?``, ``#any-of?``) itself. The corpus additionally
uses khulnasoft-specific predicates which are *not* evaluated by the binding
and are handled here:

- ``#has-parent?`` / ``#not-has-parent?`` — filter on the captured node's
  parent node type.
- ``#has-type?`` — filter on the captured node's own type.
- ``#set!``, ``#select-adjacent!``, ``#lineage-from-name!`` — metadata /
  grouping hints; treated as pass-through (``#set!`` values are still
  surfaced via ``Query.pattern_settings``).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from src.core.languages import get_language, language_for_path, make_parser

try:
    from tree_sitter import Query, QueryCursor, QueryError
except ImportError:  # pragma: no cover - tree-sitter is a hard dependency
    Query = QueryCursor = QueryError = None  # type: ignore

# Custom predicates that filter matches and must be evaluated by us.
_FILTER_PREDICATES = {"has-parent?", "not-has-parent?", "has-type?"}

# Suffix -> query-file prefix for languages whose .scm prefix differs from
# the tree-sitter module name (or where one module serves several grammars).
_SUFFIX_QUERY_PREFIX = {
    "jsx": "jsx",
    "tsx": "tsx",
    "proto": "protobuf",
    "cs": "csharp",
    "pl": "perl",
    "pm": "perl",
    "kt": "kotlin",
    "kts": "kotlin",
    "md": "markdown",
    "markdown": "markdown",
    "sh": "bash",
    "bash": "bash",
    "html": "html",
    "htm": "html",
    "vue": "vue",
    "dart": "dart",
    "php": "php",
    "rb": "ruby",
    "go": "go",
    "java": "java",
    "py": "python",
    "c": "c",
    "h": "c",
    "cpp": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
    "hpp": "cpp",
    "hh": "cpp",
    "c++": "cpp",
    "js": "javascript",
    "mjs": "javascript",
    "cjs": "javascript",
    "ts": "typescript",
    "mts": "typescript",
    "cts": "typescript",
}

# Query-prefix inheritance: typescript/tsx grammars reuse the javascript
# corpus (see the note in queries/typescript_tags.scm), and jsx/tsx add
# their own small files on top.
QUERY_INHERITANCE = {
    "jsx": ["jsx", "javascript"],
    "tsx": ["tsx", "typescript", "javascript"],
    "typescript": ["typescript", "javascript"],
}

_QUERY_CACHE: dict = {}


@dataclass
class ScmTag:
    """One definition or reference extracted from a .scm query match."""

    name: str = ""
    kind: str = ""  # e.g. "function", "class", "import"
    capture: str = ""  # full capture name, e.g. "definition.function"
    file: str = ""
    doc: Optional[str] = None
    parent: Optional[str] = None
    node_type: str = ""
    settings: dict = field(default_factory=dict)
    start: tuple = (0, 0)  # (row, col) of the definition node
    end: tuple = (0, 0)
    captures: dict = field(default_factory=dict)  # capture name -> text

    def to_dict(self) -> dict:
        d = {
            "name": self.name,
            "kind": self.kind,
            "capture": self.capture,
            "file": self.file,
            "start": {"row": self.start[0], "col": self.start[1]},
            "end": {"row": self.end[0], "col": self.end[1]},
        }
        if self.doc:
            d["doc"] = self.doc
        if self.parent:
            d["parent"] = self.parent
        if self.node_type:
            d["node_type"] = self.node_type
        if self.settings:
            d["settings"] = self.settings
        if self.captures:
            d["captures"] = self.captures
        return d


# ---------------------------------------------------------------------------
# .scm parsing helpers (predicate extraction only; matching is done by
# tree_sitter.Query)
# ---------------------------------------------------------------------------


def _tokenize_scheme(text: str):
    """Yield (kind, value) tokens: 'LPAREN', 'RPAREN', 'ATOM', 'STRING'."""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif ch == ";":
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
        elif ch == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    buf.append(text[j])
                    j += 1
            yield ("STRING", "".join(buf))
            i = j + 1
        elif ch in "()":
            yield ("LPAREN" if ch == "(" else "RPAREN", ch)
            i += 1
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n();"':
                j += 1
            yield ("ATOM", text[i:j])
            i = j


def _parse_forms(text: str):
    """Parse top-level s-expressions into nested lists of tokens."""
    tokens = list(_tokenize_scheme(text))
    pos = 0

    def parse_one():
        nonlocal pos
        kind, val = tokens[pos]
        pos += 1
        if kind == "LPAREN":
            items = []
            while pos < len(tokens) and tokens[pos][0] != "RPAREN":
                items.append(parse_one())
            pos += 1  # consume RPAREN
            return items
        if kind == "RPAREN":
            return None
        return (kind, val)  # ("ATOM"|"STRING", value)

    forms = []
    while pos < len(tokens):
        if tokens[pos][0] == "LPAREN":
            form = parse_one()
            if form is not None:
                # A pattern may be written as ``(node ...) @capture`` with the
                # capture as a top-level sibling; wrap it so _unparse keeps it.
                trailing = []
                while pos < len(tokens) and tokens[pos][0] == "ATOM" and tokens[pos][1].startswith("@"):
                    trailing.append(tokens[pos])
                    pos += 1
                if trailing:
                    form = [form] + trailing
                forms.append(form)
        else:
            pos += 1
    return forms


def _unparse(form) -> str:
    """Serialize a parsed s-expression back to query source text."""
    if isinstance(form, list):
        return "(" + " ".join(_unparse(x) for x in form) + ")"
    kind, val = form
    if kind == "STRING":
        return '"' + val.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return val


def _form_predicates(form) -> list:
    """Extract (predicate_name, [args]) filter predicates from one pattern."""
    preds = []

    def atom_value(node):
        if isinstance(node, tuple):
            return node[1]
        return node

    def walk(node):
        if isinstance(node, list) and node:
            head = node[0]
            head_val = atom_value(head)
            if isinstance(head_val, str) and head_val.startswith("#"):
                name = head_val.lstrip("#")
                if name in _FILTER_PREDICATES:
                    preds.append((name, [atom_value(a) for a in node[1:]]))
            for child in node:
                walk(child)

    walk(form)
    return preds


# ---------------------------------------------------------------------------
# Query directory / file resolution
# ---------------------------------------------------------------------------


def find_queries_dir(start: Optional[Path] = None) -> Optional[Path]:
    """Locate the ``.scm`` query corpus.

    Resolution order: ``$PARSE_QUERY_DIR``, the corpus shipped inside the
    package (``src/query/queries``, present in wheels and source checkouts),
    upward search from *start* (default: cwd) for a ``queries/`` directory
    (covers the repo-root symlink used by the Go binary), then the repo
    layout relative to this source file.
    """
    env = os.environ.get("PARSE_QUERY_DIR")
    if env:
        p = Path(env)
        if p.is_dir():
            return p
    packaged = Path(__file__).resolve().parent / "queries"
    if packaged.is_dir() and any(packaged.glob("*_tags.scm")):
        return packaged
    here = (start or Path.cwd()).resolve()
    for base in [here, *here.parents]:
        cand = base / "queries"
        if cand.is_dir() and any(cand.glob("*_tags.scm")):
            return cand
    # Fall back to the repo layout relative to this source file.
    src_root = Path(__file__).resolve().parents[2]
    cand = src_root / "queries"
    if cand.is_dir():
        return cand
    return None


def query_prefix_for_path(filepath: str) -> str:
    suffix = Path(filepath).suffix.lstrip(".").lower()
    return _SUFFIX_QUERY_PREFIX.get(suffix, suffix)


def query_files_for(queries_dir: Path, prefix: str) -> list:
    prefixes = QUERY_INHERITANCE.get(prefix, [prefix])
    files: list[Path] = []
    for p in prefixes:
        files.extend(queries_dir.glob(f"{p}_*.scm"))
    # De-duplicate while preserving order (specific files first).
    seen = set()
    out = []
    for f in files:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return sorted(out)


# ---------------------------------------------------------------------------
# Predicate evaluation
# ---------------------------------------------------------------------------


def _capture_nodes(captures: dict, cap_name: str) -> list:
    if not cap_name.startswith("@"):
        return []
    return captures.get(cap_name[1:], []) or []


def _node_types_arg(args: list) -> list:
    return [a for a in args[1:] if isinstance(a, str)]


def _eval_filter_predicates(preds: list, captures: dict) -> bool:
    """Return True if the match survives all custom filter predicates."""
    for name, args in preds:
        if not args:
            continue
        cap = args[0]
        nodes = _capture_nodes(captures, cap)
        if not nodes:
            return False
        types = _node_types_arg(args)
        if name in ("has-parent?", "not-has-parent?"):
            ok = True
            for node in nodes:
                parent = node.parent
                ptype = parent.type if parent else ""
                hit = ptype in types
                if name == "has-parent?" and not hit:
                    ok = False
                    break
                if name == "not-has-parent?" and hit:
                    ok = False
                    break
            if not ok:
                return False
        elif name == "has-type?":
            for node in nodes:
                if node.type not in types:
                    return False
    return True


# ---------------------------------------------------------------------------
# Tag extraction
# ---------------------------------------------------------------------------


def _node_text(node, source: bytes) -> str:
    try:
        return source[node.start_byte : node.end_byte].decode("utf-8", "replace")
    except Exception:
        return ""


def _first_text(captures: dict, *names: str, source: bytes = b"") -> str:
    for n in names:
        nodes = captures.get(n) or []
        if nodes:
            return _node_text(nodes[0], source).strip()
    return ""


def _point(node) -> tuple:
    return (node.start_point.row, node.start_point.column)


def _end_point(node) -> tuple:
    return (node.end_point.row, node.end_point.column)


_NAME_CAPTURES = (
    "name",
    "function_name",
    "class_name",
    "exception_name",
    "import_name",
    "type_name",
    "field_name",
    "variable_name",
)
_DOC_CAPTURES = ("doc", "docstring", "comment")
_PARENT_CAPTURES = ("parent", "module")

# Name-capture priority per definition kind. Queries that capture several
# names in one match (e.g. decorator patterns capture the decorator as
# ``@name`` and the decorated symbol as ``@function_name``/``@class_name``)
# need the kind-appropriate capture, not just the first ``@name``.
_KIND_NAME_PRIORITY = {
    "function": ("function_name", "name"),
    "method": ("function_name", "name"),
    "constructor": ("function_name", "name"),
    "class": ("class_name", "name"),
    "interface": ("class_name", "type_name", "name"),
    "enum": ("class_name", "type_name", "name"),
    "type": ("type_name", "class_name", "name"),
    "exception": ("exception_name", "class_name", "name"),
    "variable": ("variable_name", "name"),
    "constant": ("variable_name", "name"),
    "field": ("field_name", "name"),
    "import": ("import_name", "name"),
}


def _name_for_kind(kind: str, captures: dict, source: bytes) -> str:
    for cap in _KIND_NAME_PRIORITY.get(kind, _NAME_CAPTURES):
        text = _first_text(captures, cap, source=source)
        if text:
            return text
    return ""


def _build_tags(pattern_index: int, captures: dict, query_obj, filepath: str, source: bytes) -> list:
    """Convert one accepted query match into zero or more ScmTag entries."""
    settings = {}
    try:
        settings = dict(query_obj.pattern_settings(pattern_index) or {})
    except Exception:
        pass

    def_nodes = []
    for cap_name in captures:
        if cap_name.startswith("definition."):
            for node in captures[cap_name]:
                def_nodes.append((cap_name, node))

    if not def_nodes:
        return []

    # Shared context for the whole match.
    doc_text = _first_text(captures, *_DOC_CAPTURES, source=source) or None
    parent_text = _first_text(captures, *_PARENT_CAPTURES, source=source) or None
    cap_texts = {k: _node_text(v[0], source).strip() for k, v in captures.items() if v}

    tags = []
    for cap_name, node in def_nodes:
        kind = cap_name[len("definition.") :]
        nm = _name_for_kind(kind, captures, source)
        if not nm:
            # Fall back to the captured node's own identifier child text.
            nm = _node_text(node, source).split("\n", 1)[0].strip()[:120]
        tags.append(
            ScmTag(
                name=nm,
                kind=kind,
                capture=cap_name,
                file=filepath,
                doc=doc_text,
                parent=parent_text,
                node_type=node.type,
                settings=settings,
                start=_point(node),
                end=_end_point(node),
                captures=cap_texts,
            )
        )
    return tags


def _build_references(captures: dict, filepath: str, source: bytes) -> list:
    refs = []
    parent_text = _first_text(captures, *_PARENT_CAPTURES, source=source) or None
    for cap_name, nodes in captures.items():
        if not cap_name.startswith("reference."):
            continue
        kind = cap_name[len("reference.") :]
        for node in nodes:
            nm = _first_text(captures, "name", "exception_name", "function_name", source=source)
            if not nm:
                nm = _node_text(node, source).strip()[:120]
            refs.append(
                ScmTag(
                    name=nm,
                    kind=kind,
                    capture=cap_name,
                    file=filepath,
                    parent=parent_text,
                    start=_point(node),
                    end=_end_point(node),
                )
            )
    return refs


# Kinds that cannot act as enclosing scopes for lineage.
_NON_SCOPE_KINDS = {"import", "decorator", "property", "variable", "constant", "field", "exception_handler"}


def _span(s: dict) -> tuple:
    return ((s["start"]["row"], s["start"]["col"]), (s["end"]["row"], s["end"]["col"]))


def _strictly_contains(a: dict, b: dict) -> bool:
    (a0, a1), (b0, b1) = _span(a), _span(b)
    return a0 <= b0 and a1 >= b1 and (a0, a1) != (b0, b1)


def _add_lineage(symbols: list) -> None:
    """Attach ``lineage``/``lineage_types`` — enclosing definition scopes.

    Mirrors the Go binary's ``Lineage: [Foo]`` / ``Lineage types: [class]``
    output: every other symbol whose span strictly contains this one is an
    ancestor scope, ordered outermost → innermost.
    """
    if len(symbols) > 2000:
        return  # O(n²); skip rather than stall on pathological files
    for s in symbols:
        if s["kind"] in _NON_SCOPE_KINDS or not s.get("name"):
            continue
        containers = [
            o
            for o in symbols
            if o is not s and o.get("name") and o["kind"] not in _NON_SCOPE_KINDS and _strictly_contains(o, s)
        ]
        if not containers:
            continue
        containers.sort(key=lambda o: (_span(o)[0], tuple(-c for c in _span(o)[1])))
        s["lineage"] = [o["name"] for o in containers]
        s["lineage_types"] = [o["kind"] for o in containers]


def _dedup_contained(items: list) -> list:
    """Drop entries strictly contained in another entry with same kind+name.

    Different query files can capture both a wrapper node (e.g.
    ``decorated_definition``) and its inner node (``class_definition``) for the
    same symbol; keep the outermost span. Entries with the same node type are
    never containment-deduped, so genuinely nested same-name symbols survive.
    """

    def key(t):
        return (t.get("kind"), t.get("name"), t.get("file"))

    def contains(a, b):
        return (a["start"]["row"], a["start"]["col"]) <= (b["start"]["row"], b["start"]["col"]) and (
            a["end"]["row"],
            a["end"]["col"],
        ) >= (b["end"]["row"], b["end"]["col"])

    out = []
    for t in items:
        k = key(t)
        dominated = False
        for other in items:
            if other is t or key(other) != k or other.get("node_type") == t.get("node_type"):
                continue
            o_span = ((other["start"]["row"], other["start"]["col"]), (other["end"]["row"], other["end"]["col"]))
            t_span = ((t["start"]["row"], t["start"]["col"]), (t["end"]["row"], t["end"]["col"]))
            if o_span != t_span and contains(other, t):
                dominated = True
                break
        if not dominated:
            out.append(t)
    # Exact duplicates (same span) — keep first occurrence.
    seen = set()
    uniq = []
    for t in out:
        sig = (
            t.get("kind"),
            t.get("name"),
            t.get("file"),
            t["start"]["row"],
            t["start"]["col"],
            t["end"]["row"],
            t["end"]["col"],
        )
        if sig not in seen:
            seen.add(sig)
            uniq.append(t)
    return uniq


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _compiled_queries(lang_name: str, files: list, language):
    """Compile every top-level pattern of every query file individually.

    Returns (entries, warnings) where each entry is
    ``(path, Query, pattern_preds)``. Per-pattern compilation keeps one
    incompatible pattern (grammar drift) from disabling a whole file.
    """
    out = []
    warnings = []
    for f in files:
        try:
            mtime = f.stat().st_mtime
            text = f.read_text(encoding="utf-8")
        except OSError as e:
            warnings.append(f"{f.name}: unreadable: {e}")
            continue
        try:
            forms = _parse_forms(text)
        except Exception as e:
            warnings.append(f"{f.name}: failed to parse query source: {e}")
            continue
        for idx, form in enumerate(forms):
            src = _unparse(form)
            key = (lang_name, str(f), mtime, idx)
            cached = _QUERY_CACHE.get(key)
            if cached is None:
                try:
                    cached = (Query(language, src), _form_predicates(form))
                except QueryError as e:
                    warnings.append(f"{f.name} pattern {idx}: {e}")
                    continue
                except Exception as e:  # pragma: no cover - defensive
                    warnings.append(f"{f.name} pattern {idx}: failed: {e}")
                    continue
                _QUERY_CACHE[key] = cached
                if len(_QUERY_CACHE) > 512:  # crude bound
                    _QUERY_CACHE.clear()
            q, preds = cached
            out.append((f, q, preds))
    return out, warnings


def tags_for_source(
    source: bytes, filepath: str, library: Optional[str] = None, queries_dir: Optional[Path] = None
) -> dict:
    """Run the .scm tag-query corpus for *filepath* over *source*.

    Returns a dict with ``symbols`` (definitions), ``references``,
    ``queries`` (files used), ``warnings`` and ``error``.
    """
    from src.contracts.version import SCHEMA_VERSION

    result: dict = {
        "file": filepath,
        "schema_version": SCHEMA_VERSION,
        "symbols": [],
        "references": [],
        "queries": [],
        "warnings": [],
        "error": None,
    }
    if Query is None:
        result["error"] = "tree-sitter is not installed"
        return result

    qdir = Path(queries_dir) if queries_dir else find_queries_dir()
    if qdir is None:
        result["error"] = "queries directory not found (set PARSE_QUERY_DIR)"
        return result

    lang_name = language_for_path(filepath)
    prefix = query_prefix_for_path(filepath)
    files = query_files_for(qdir, prefix)
    if not files:
        result["error"] = f"no .scm queries for '{prefix}' (language '{lang_name}')"
        return result

    try:
        language = get_language(lang_name, library)
    except Exception as e:
        result["error"] = f"language '{lang_name}' unavailable: {e}"
        return result

    try:
        parser = make_parser(language)
        tree = parser.parse(source)
    except Exception as e:
        result["error"] = f"parse failed: {e}"
        return result

    compiled, warnings = _compiled_queries(lang_name, files, language)
    result["warnings"].extend(warnings)
    seen_q = []
    for f, _, _ in compiled:
        if str(f) not in seen_q:
            seen_q.append(str(f))
    result["queries"] = seen_q

    if not compiled:
        result["error"] = "all query files failed to compile"
        return result

    for fpath, query_obj, preds in compiled:
        try:
            cursor = QueryCursor(query_obj)
            matches = cursor.matches(tree.root_node)
        except Exception as e:
            result["warnings"].append(f"{fpath.name}: query execution failed: {e}")
            continue
        for pattern_index, captures in matches:
            if preds and not _eval_filter_predicates(preds, captures):
                continue
            result["symbols"].extend(
                t.to_dict() for t in _build_tags(pattern_index, captures, query_obj, filepath, source)
            )
            result["references"].extend(t.to_dict() for t in _build_references(captures, filepath, source))

    result["symbols"] = _dedup_contained(result["symbols"])
    result["references"] = _dedup_contained(result["references"])
    _add_lineage(result["symbols"])
    result["symbols"].sort(key=lambda s: (s["start"]["row"], s["start"]["col"]))
    result["references"].sort(key=lambda s: (s["start"]["row"], s["start"]["col"]))
    return result
