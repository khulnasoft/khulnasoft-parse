import os

import pytest

from src.contracts.types import DependencyEdge, FileAnalysis, Symbol
from src.core.languages import language_for_path, normalize_language_name
from src.graph.relations import CodeGraph, GraphEdge, GraphNode
from src.graph.traversal import find_paths, impact_analysis, reverse_lookup
from src.index.store import AnalysisStore
from src.index.workspace import WorkspaceIndex
from src.kernel.orchestrator import SystemKernel


@pytest.fixture()
def kernel():
    return SystemKernel(workspace=WorkspaceIndex(db_path=":memory:"))


@pytest.fixture()
def py_file(tmp_path):
    f = tmp_path / "sample.py"
    f.write_text("def hello():\n    return 1\n\nclass Greeter:\n    def greet(self):\n        return hello()\n")
    return str(f)


# --- BUG-001 regression: cache freshness ---

def test_analyze_reflects_file_edits(kernel, tmp_path):
    f = tmp_path / "a.py"
    f.write_text("def one():\n    pass\n")
    ctx1 = kernel.analyze(str(f))
    assert ctx1.analysis is not None
    n1 = len(ctx1.analysis.symbols)

    f.write_text("def one():\n    pass\n\ndef two():\n    pass\n")
    # ensure mtime actually changes
    os.utime(str(f), None)
    ctx2 = kernel.analyze(str(f))
    assert len(ctx2.analysis.symbols) > n1


def test_store_load_requires_matching_mtime():
    store = AnalysisStore(db_path=":memory:")
    analysis = FileAnalysis(file="x.py", language="python",
                            symbols=[Symbol(name="foo", kind="function")])
    store.store(analysis, mtime=100.0, size=10)
    assert store.load("x.py", mtime=100.0, size=10) is not None
    assert store.load("x.py", mtime=200.0, size=10) is None
    assert store.load("x.py", mtime=100.0, size=11) is None
    store.close()


def test_workspace_get_returns_none_for_missing_file(kernel):
    assert kernel.workspace.get("/nonexistent/path.py") is None


# --- BUG-003 regression: AST modes independent of analysis cache ---

def test_parse_ast_output_not_empty_when_indexed(kernel, py_file):
    # populate the analysis cache first
    ctx = kernel.analyze(py_file)
    assert ctx.analysis is not None
    # AST-mode path must still produce a full parse result
    ctx2 = kernel.parse_source(py_file)
    assert ctx2.parse_result is not None
    assert ctx2.parse_result.root.type == "module"
    assert ctx2.normalized_nodes


def test_parse_source_twice_identical(kernel, py_file):
    a = kernel.parse_source(py_file)
    b = kernel.parse_source(py_file)
    from src.core.ast_normalizer import node_to_dict, normalize_full
    assert node_to_dict(normalize_full(a.parse_result)) == \
           node_to_dict(normalize_full(b.parse_result))


# --- diff unit tests (BUG-002) ---

def _leaf(t, text):
    from src.core.parser import ASTNode
    return ASTNode(type=t, start_byte=0, end_byte=0, start_point=(0, 0),
                   end_point=(0, 0), is_named=True, text=text)


def _node(t, children):
    from src.core.parser import ASTNode
    return ASTNode(type=t, start_byte=0, end_byte=0, start_point=(0, 0),
                   end_point=(0, 0), is_named=True, children=children)


def test_ast_diff_identical():
    from src.cli.commands.diff import _diff
    tree = _node("module", [_leaf("identifier", "x"), _leaf("number", "1")])
    out = {"added": [], "removed": [], "modified": []}
    _diff(tree, tree, "root", out)
    assert out == {"added": [], "removed": [], "modified": []}


def test_ast_diff_detects_insert_and_modify():
    from src.cli.commands.diff import _diff
    a = _node("module", [_leaf("identifier", "x")])
    b = _node("module", [_leaf("identifier", "x"), _leaf("number", "2")])
    out = {"added": [], "removed": [], "modified": []}
    _diff(a, b, "root", out)
    assert len(out["added"]) == 1 and out["added"][0]["type"] == "number"

    c = _node("module", [_leaf("identifier", "y")])
    out2 = {"added": [], "removed": [], "modified": []}
    _diff(a, c, "root", out2)
    assert len(out2["modified"]) == 1


# --- graph traversal ---

def _graph():
    g = CodeGraph()
    g.add_node(GraphNode(id="a.py:foo", label="foo", kind="function", file="a.py"))
    g.add_node(GraphNode(id="b.py:bar", label="bar", kind="function", file="b.py"))
    g.add_edge(GraphEdge(source="a.py:foo", target="b.py:bar", relation="calls"))
    return g


def test_reverse_lookup_finds_caller():
    res = reverse_lookup(_graph(), "bar")
    assert any(r["caller"] == "a.py:foo" for r in res)


def test_impact_analysis_bfs():
    res = impact_analysis(_graph(), "bar", depth=3)
    assert "a.py:foo" in res["dependents"]


def test_find_paths():
    paths = find_paths(_graph(), "foo", "bar")
    assert paths and paths[0][0] == "a.py:foo"


# --- language registry ---

def test_language_for_path():
    assert language_for_path("x/test.py") == "python"
    assert language_for_path("x/test.tsx") == "tsx"
    assert language_for_path("x/test.cs") == "c_sharp"
    assert language_for_path("x/test.kt") == "kotlin"
    assert normalize_language_name("csharp") == "c_sharp"
    assert normalize_language_name("Go") == "go"


# --- cross-file graph resolution (FEAT-001) ---

def test_build_from_reports_resolves_cross_file_calls():
    from src.graph.builder import build_from_reports
    a = FileAnalysis(file="a.py", language="python",
                     symbols=[Symbol(name="helper", kind="function")])
    b = FileAnalysis(file="b.py", language="python",
                     symbols=[Symbol(name="main", kind="function")],
                     dependencies=[DependencyEdge(source="main", target="helper",
                                                  relation="calls")])
    g = build_from_reports([a, b])
    call_edges = [e for e in g.edges if e.relation == "calls"]
    assert call_edges and call_edges[0].target == "a.py:helper"
    assert call_edges[0].source == "b.py:main"


def test_build_from_reports_ambiguous_name_edges_to_all():
    from src.graph.builder import build_from_reports
    a = FileAnalysis(file="a.py", language="python",
                     symbols=[Symbol(name="dup", kind="function")])
    c = FileAnalysis(file="c.py", language="python",
                     symbols=[Symbol(name="dup", kind="function")])
    b = FileAnalysis(file="b.py", language="python",
                     symbols=[Symbol(name="caller", kind="function")],
                     dependencies=[DependencyEdge(source="caller", target="dup",
                                                  relation="calls")])
    g = build_from_reports([a, b, c])
    targets = {e.target for e in g.edges if e.relation == "calls"}
    assert targets == {"a.py:dup", "c.py:dup"}


def test_build_from_reports_prefers_same_file_symbol():
    from src.graph.builder import build_from_reports
    a = FileAnalysis(file="a.py", language="python",
                     symbols=[Symbol(name="dup", kind="function")])
    b = FileAnalysis(file="b.py", language="python",
                     symbols=[Symbol(name="dup", kind="function"),
                              Symbol(name="caller", kind="function")],
                     dependencies=[DependencyEdge(source="caller", target="dup",
                                                  relation="calls")])
    g = build_from_reports([a, b])
    targets = {e.target for e in g.edges if e.relation == "calls"}
    assert targets == {"b.py:dup"}


# --- report scanning (BUG-003) ---

def test_iter_source_files_skips_hidden_and_gitignored(kernel, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / ".hidden.py").write_text("x = 1\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hook.py").write_text("x = 1\n")
    (tmp_path / "ignored.py").write_text("x = 1\n")
    (tmp_path / ".gitignore").write_text("ignored.py\n")
    (tmp_path / "notes.txt").write_text("not code\n")

    files = {str(f) for f in kernel.iter_source_files(str(tmp_path))}
    assert str(tmp_path / "a.py") in files
    assert str(tmp_path / "ignored.py") not in files
    assert str(tmp_path / ".hidden.py") not in files
    assert not any(".git" in f for f in files)
    assert not any(f.endswith(".txt") for f in files)


# --- G-03 regression: workspace traverse refreshes stale index entries ---

def test_workspace_traverse_refreshes_stale_file(kernel, tmp_path):
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("def helper():\n    pass\n")
    b.write_text("def main():\n    helper()\n")
    kernel.report(str(tmp_path))

    before = kernel.workspace_traverse("helper", traversal="reverse")
    assert before.get("indexed_files") == 2
    assert before.get("refreshed_files") == 0

    # Edit a.py: add a new symbol; the stale index entry must be refreshed.
    a.write_text("def helper():\n    pass\n\ndef added_later():\n    pass\n")
    os.utime(str(a), None)
    after = kernel.workspace_traverse("helper", traversal="reverse")
    assert after.get("refreshed_files") == 1
    # The refreshed analysis is re-indexed: new symbol is searchable.
    names = {s.name for an in kernel.workspace_analyses()[0] for s in an.symbols}
    assert "added_later" in names


def test_workspace_traverse_drops_deleted_files(kernel, tmp_path):
    a = tmp_path / "a.py"
    a.write_text("def only_here():\n    pass\n")
    kernel.report(str(tmp_path))
    assert kernel.workspace_traverse("only_here")["indexed_files"] == 1

    a.unlink()
    res = kernel.workspace_traverse("only_here")
    assert res.get("indexed_files") == 0 or "error" in res
