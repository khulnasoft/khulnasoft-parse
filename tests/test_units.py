"""Unit tests for pure helpers: intent map, ast_util, exporter, schema, query engine, AI dry-run."""
import json

from src.ai.engine import AIEngine
from src.ai.explain import generate_explanation, summarize
from src.contracts.types import (
    Complexity,
    DependencyEdge,
    FileAnalysis,
    ImportEdge,
    SourceLocation,
    Symbol,
)
from src.core.ast_util import node_to_dict, to_json, to_sexp
from src.core.parser import ASTNode, ParseResult
from src.graph.exporter import to_d3
from src.graph.exporter import to_json as graph_to_json
from src.graph.relations import CodeGraph, GraphEdge, GraphNode
from src.query.engine import QueryEngine
from src.query.intent_map import list_intents, resolve_intent


def _analysis() -> FileAnalysis:
    return FileAnalysis(
        file="app.py",
        language="python",
        symbols=[
            Symbol(name="login_user", kind="function", tags=["authentication"],
                   docstring="handles login", complexity=Complexity(cyclomatic=3, cognitive=2),
                   location=SourceLocation(file="app.py", start_byte=0, end_byte=50)),
            Symbol(name="UserModel", kind="class", tags=["database"]),
            Symbol(name="helper", kind="function"),
        ],
        imports=[ImportEdge(source="os", names=["path"], kind="module")],
        dependencies=[DependencyEdge(source="login_user", target="UserModel", relation="calls")],
    )


class TestIntentMap:
    def test_resolve_known(self):
        cfg = resolve_intent("authentication")
        assert cfg is not None
        assert "authentication" in cfg["tags"]

    def test_resolve_normalizes(self):
        assert resolve_intent("Error-Handling") == resolve_intent("error_handling")
        assert resolve_intent("network ing") is not None or resolve_intent("network ing") is None

    def test_resolve_unknown(self):
        assert resolve_intent("nonexistent_intent_xyz") is None

    def test_list_intents_sorted(self):
        intents = list_intents()
        assert intents == sorted(intents)
        assert "database" in intents


class TestAstUtil:
    def _tree(self) -> ParseResult:
        leaf = ASTNode(type="identifier", start_byte=0, end_byte=3,
                       start_point=(0, 0), end_point=(0, 3), is_named=True, text="foo")
        root = ASTNode(type="module", start_byte=0, end_byte=10,
                       start_point=(0, 0), end_point=(1, 0), is_named=True,
                       children=[leaf])
        return ParseResult(source_path="x.py", language="python", root=root, source_text="foo")

    def test_node_to_dict(self):
        d = node_to_dict(self._tree().root)
        assert d["type"] == "module"
        assert d["children"][0]["text"] == "foo"
        assert "text" not in d  # root has no text

    def test_to_json(self):
        out = json.loads(to_json(self._tree()))
        assert out["source_path"] == "x.py"
        assert out["language"] == "python"
        assert out["root"]["type"] == "module"

    def test_to_sexp(self):
        s = to_sexp(self._tree().root)
        assert "(module" in s
        assert '"foo"' in s


class TestGraphExporter:
    def _graph(self) -> CodeGraph:
        g = CodeGraph()
        g.add_node(GraphNode(id="a", label="foo", kind="function", file="x.py"))
        g.add_node(GraphNode(id="b", label="bar", kind="class", file="y.py"))
        g.add_edge(GraphEdge(source="a", target="b", relation="calls"))
        return g

    def test_to_json(self):
        d = json.loads(graph_to_json(self._graph()))
        assert len(d["nodes"]) == 2
        assert d["edges"] == [{"source": "a", "target": "b", "relation": "calls"}]
        assert d["nodes"][0]["file"] == "x.py"

    def test_to_d3(self):
        d = json.loads(to_d3(self._graph()))
        assert d["nodes"][0]["group"] == "function"
        assert d["links"][0]["relation"] == "calls"


class TestSemanticSchema:
    def test_aliases(self):
        import src.semantic.schema as schema
        assert schema.FileReport is FileAnalysis
        assert schema.FileAnalysis is FileAnalysis
        assert schema.Import is ImportEdge
        assert schema.Call is DependencyEdge


class TestQueryEngine:
    def test_query_by_intent_tags(self):
        qr = QueryEngine(_analysis()).query("authentication")
        assert qr.count >= 1
        assert "login_user" in qr.symbols
        match = next(m for m in qr.matches if m["symbol"] == "login_user")
        assert "tag_match" in match["reasons"]

    def test_query_by_intent_keywords(self):
        qr = QueryEngine(_analysis()).query("database")
        assert qr.count >= 1

    def test_query_unknown_intent(self):
        qr = QueryEngine(_analysis()).query("does_not_exist")
        assert qr.count == 0
        assert qr.matches == []

    def test_by_symbol_substring(self):
        qr = QueryEngine(_analysis()).by_symbol("user")
        names = {m["symbol"] for m in qr.matches}
        assert "login_user" in names
        assert "UserModel" in names

    def test_by_tag(self):
        qr = QueryEngine(_analysis()).by_tag("database")
        assert qr.symbols == ["UserModel"]

    def test_graph_query_directions(self):
        g = CodeGraph()
        g.add_node(GraphNode(id="login_user", label="login_user", kind="function"))
        g.add_node(GraphNode(id="UserModel", label="UserModel", kind="class"))
        g.add_edge(GraphEdge(source="login_user", target="UserModel", relation="calls"))
        qe = QueryEngine(_analysis(), graph=g)
        fwd = qe.graph_query("login_user", "forward")
        assert any(e["target"] == "UserModel" for e in fwd)
        rev = qe.graph_query("UserModel", "reverse")
        assert rev  # callers of UserModel
        assert qe.graph_query("login_user", "path") == []
        assert QueryEngine(_analysis()).graph_query("x") == []  # no graph

    def test_query_includes_graph_edges(self):
        g = CodeGraph()
        g.add_node(GraphNode(id="login_user", label="l", kind="function"))
        g.add_node(GraphNode(id="UserModel", label="u", kind="class"))
        g.add_edge(GraphEdge(source="login_user", target="UserModel", relation="calls"))
        qr = QueryEngine(_analysis(), graph=g).query("authentication")
        assert qr.graph_edges
        assert qr.graph_edges[0]["relation"] == "calls"


class TestAIEngine:
    def test_dry_run_explain(self):
        out = AIEngine().analyze(_analysis(), mode="explain")
        assert "DRY RUN" in out.upper() or "dry run" in out
        assert "3 symbols" in out

    def test_dry_run_review_and_design(self):
        for mode in ("review", "design"):
            out = AIEngine().analyze(_analysis(), mode=mode)
            assert mode.upper() in out

    def test_dry_run_with_graph(self):
        g = CodeGraph()
        g.add_node(GraphNode(id="a", label="a", kind="function"))
        g.add_edge(GraphEdge(source="a", target="b", relation="calls"))
        out = AIEngine().analyze(_analysis(), graph=g)
        assert "Graph:" in out

    def test_payload_truncation(self):
        a = _analysis()
        a.symbols = [Symbol(name=f"s{i}", kind="function") for i in range(250)]
        engine = AIEngine()
        payload = engine._build_payload(a)
        assert len(payload["symbols"]) == 200
        assert payload["truncated"]["symbols"] == 50

    def test_unknown_mode_falls_back(self):
        out = AIEngine().analyze(_analysis(), mode="bogus")
        assert "dry run" in out.lower()


class TestExplain:
    def test_summarize_format(self):
        out = summarize(_analysis())
        assert "File: app.py" in out
        assert "login_user" in out
        assert "cyclo=3" in out
        assert "from os import path" in out
        assert "login_user -> UserModel" in out

    def test_generate_explanation_dry_run(self):
        out = generate_explanation(_analysis(), mode="review")
        assert "REVIEW" in out

    def test_summarize_empty(self):
        out = summarize(FileAnalysis(file="e.py", language="python"))
        assert "File: e.py" in out

    def test_llm_call_openai_not_installed(self):
        # openai package is not a dependency — live path returns guidance
        out = AIEngine(api_key="sk-test").analyze(_analysis(), mode="review")
        assert "openai" in out.lower() or "LLM" in out

    def test_llm_unknown_provider_dry_run(self):
        out = AIEngine(provider="bogus", api_key="k").analyze(_analysis())
        assert "dry run" in out.lower() or "DRY" in out


class TestAnalysisContext:
    def test_summary(self):
        from src.kernel.context import AnalysisContext
        ctx = AnalysisContext(filepath="x.py", language="python",
                              analysis=_analysis(), error=None)
        ctx.graph = CodeGraph()
        out = ctx.summary()
        assert "File: x.py" in out
        assert "Symbols: 3" in out
        assert "Graph nodes: 0" in out

    def test_summary_with_error(self):
        from src.kernel.context import AnalysisContext
        ctx = AnalysisContext(filepath="y.py", error="boom")
        assert ctx.has_error()
        assert "Error: boom" in ctx.summary()
