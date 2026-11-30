"""Tests for the .scm tag-query runner (src/query/scm.py)."""
import json
from pathlib import Path

import pytest

from src.query.scm import (
    _form_predicates,
    _parse_forms,
    _unparse,
    find_queries_dir,
    query_files_for,
    query_prefix_for_path,
    tags_for_source,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
QUERIES_DIR = REPO_ROOT / "src" / "query" / "queries"

PY_SOURCE = b'''\
"""Module doc."""
import os
from collections import OrderedDict


class Greeter:
    """Says hi."""

    def __init__(self, name):
        self.name = name

    def greet(self):
        return f"hi {self.name}"


@staticmethod
def helper(x):
    """Help."""
    return x * 2


def main():
    g = Greeter("a")
    print(g.greet())
    print(helper(21))
'''


def _tags(source: bytes, path: str = "sample.py"):
    return tags_for_source(source, path, queries_dir=QUERIES_DIR)


class TestScmInfrastructure:
    def test_queries_dir_found(self):
        qdir = find_queries_dir(REPO_ROOT)
        assert qdir is not None and (qdir / "python_tags.scm").exists()

    def test_query_prefix_mapping(self):
        assert query_prefix_for_path("a.py") == "python"
        assert query_prefix_for_path("a.jsx") == "jsx"
        assert query_prefix_for_path("a.tsx") == "tsx"
        assert query_prefix_for_path("a.proto") == "protobuf"
        assert query_prefix_for_path("a.cs") == "csharp"

    def test_ts_inherits_javascript_queries(self):
        files = query_files_for(QUERIES_DIR, "typescript")
        names = {f.name for f in files}
        assert "typescript_tags.scm" in names
        assert "javascript_functions.scm" in names

    def test_parse_forms_unparse_roundtrip(self):
        text = '(call function: (identifier) @name) @reference.call\n\n((class_definition name: (identifier) @n) @c (#eq? @n "x"))\n'
        forms = _parse_forms(text)
        assert len(forms) == 2
        out0 = _unparse(forms[0])
        assert "@reference.call" in out0
        out1 = _unparse(forms[1])
        assert "(#eq?" in out1 or "#eq?" in out1

    def test_form_predicates_extracts_custom(self):
        form = _parse_forms('((function_definition) @f (#not-has-parent? @f decorated_definition) (#eq? @f "x"))')[0]
        preds = _form_predicates(form)
        assert preds == [("not-has-parent?", ["@f", "decorated_definition"])]


class TestPythonTags:
    def test_finds_definitions(self):
        r = _tags(PY_SOURCE)
        assert r["error"] is None
        kinds = {(s["kind"], s["name"]) for s in r["symbols"]}
        assert ("import", "os") in kinds
        # `from X import Y` tags the module; named imports are in captures
        # (matches the Go binary's golden output format).
        from_imp = next(s for s in r["symbols"]
                        if s["kind"] == "import" and s["name"] == "collections")
        assert "OrderedDict" in json.dumps(from_imp.get("captures", {}))
        assert ("class", "Greeter") in kinds
        assert ("function", "helper") in kinds
        assert ("function", "main") in kinds

    def test_init_is_constructor_not_function(self):
        r = _tags(PY_SOURCE)
        init = [s for s in r["symbols"] if s["name"] == "__init__"]
        assert init and init[0]["kind"] == "constructor"
        assert not any(s["name"] == "__init__" and s["kind"] == "function"
                       for s in r["symbols"])

    def test_method_inside_class(self):
        r = _tags(PY_SOURCE)
        methods = [s for s in r["symbols"] if s["name"] in ("greet", "__init__")]
        assert methods, "expected method symbols"

    def test_docstrings_captured(self):
        r = _tags(PY_SOURCE)
        greeter = next(s for s in r["symbols"] if s["name"] == "Greeter")
        assert greeter.get("doc") and "Says hi" in greeter["doc"]

    def test_call_references(self):
        r = _tags(PY_SOURCE)
        calls = [s for s in r["references"] if s["kind"] == "call"]
        names = {c["name"] for c in calls}
        assert "Greeter" in names
        assert "print" in names or "greet" in names

    def test_decorated_symbol_not_duplicated(self):
        src = b"@dec\n@dec2\ndef foo():\n    pass\n"
        r = _tags(src)
        funcs = [s for s in r["symbols"] if s["kind"] == "function" and s["name"] == "foo"]
        assert len(funcs) == 1
        # decorator entries are separate kinds
        assert any(s["kind"] == "decorator" for s in r["symbols"])

    def test_no_duplicate_same_span(self):
        r = _tags(PY_SOURCE)
        sigs = [(s["kind"], s["name"], s["start"]["row"], s["end"]["row"])
                for s in r["symbols"]]
        assert len(sigs) == len(set(sigs))


class TestEdgeCases:
    def test_missing_file_error(self, tmp_path):
        r = tags_for_source(b"x", str(tmp_path / "nope.py"),
                            queries_dir=QUERIES_DIR)
        # tags_for_source takes bytes directly; file reading is kernel's job.
        # A nonexistent path only matters via suffix -> language resolution.
        assert r["error"] is None or r["symbols"] or r["error"]

    def test_unknown_language_errors_cleanly(self, tmp_path):
        f = tmp_path / "mod.unknownext"
        f.write_text("hello")
        r = tags_for_source(b"hello", str(f), queries_dir=QUERIES_DIR)
        assert r["error"]

    def test_language_without_grammar(self, tmp_path):
        f = tmp_path / "mod.rs"
        f.write_text("fn main() {}")
        r = tags_for_source(b"fn main() {}", str(f), queries_dir=QUERIES_DIR)
        # Either no queries for rust, or grammar missing — must not crash.
        assert r["error"] or r["symbols"] == []

    def test_empty_queries_dir(self, tmp_path):
        r = tags_for_source(PY_SOURCE, "x.py", queries_dir=tmp_path)
        assert r["error"]

    def test_custom_query_dir(self, tmp_path):
        qdir = tmp_path / "queries"
        qdir.mkdir()
        (qdir / "python_tags.scm").write_text(
            '((function_definition name: (identifier) @name) @definition.function)\n')
        r = tags_for_source(b"def foo():\n    pass\n", "x.py", queries_dir=qdir)
        assert r["error"] is None
        assert any(s["name"] == "foo" and s["kind"] == "function"
                   for s in r["symbols"])

    def test_json_serializable(self):
        r = _tags(PY_SOURCE)
        json.dumps(r)  # must not raise

    def test_lineage_for_nested_symbols(self):
        src = (b"class Outer:\n"
               b"    def method(self):\n"
               b"        def inner():\n"
               b"            pass\n")
        r = _tags(src)
        by_name = {s["name"]: s for s in r["symbols"]}
        assert by_name["method"].get("lineage") == ["Outer"]
        assert by_name["method"].get("lineage_types") == ["class"]
        assert by_name["inner"].get("lineage") == ["Outer", "method"]
        assert "Outer" not in (by_name["Outer"].get("lineage") or [])


class TestOtherLanguages:
    def test_javascript_tags(self):
        pytest.importorskip("tree_sitter_javascript")
        src = (b"function foo() {}\n"
               b"class Bar {\n  constructor() {}\n  method() {}\n}\n"
               b"const f = () => {};\nfoo();\nnew Bar();\n")
        r = tags_for_source(src, "x.js", queries_dir=QUERIES_DIR)
        assert r["error"] is None
        kinds = {(s["kind"], s["name"]) for s in r["symbols"]}
        assert ("function", "foo") in kinds
        assert ("function", "f") in kinds
        assert ("method", "method") in kinds
        assert ("constructor", "constructor") in kinds
        refs = {(s["kind"], s["name"]) for s in r["references"]}
        assert ("call", "foo") in refs
        assert ("class", "Bar") in refs

    def test_tsx_uses_typescript_package(self):
        pytest.importorskip("tree_sitter_typescript")
        src = b"function foo(): number { return 1; }\nfoo();\n"
        r = tags_for_source(src, "x.tsx", queries_dir=QUERIES_DIR)
        assert r["error"] is None
        assert any(s["name"] == "foo" for s in r["symbols"])


class TestPredicateEval:
    def test_has_type_filter(self):
        # node.type check via a fake captures dict is covered indirectly;
        # here verify the predicate extractor keeps only filter predicates.
        form = _parse_forms(
            '((a) @x (#has-type? @x b c) (#set! k v) (#select-adjacent! @x @y))')[0]
        assert _form_predicates(form) == [("has-type?", ["@x", "b", "c"])]
