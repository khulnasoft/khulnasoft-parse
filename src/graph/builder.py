from src.contracts.types import FileAnalysis

from .relations import CodeGraph, GraphEdge, GraphNode


def _qualified_id(analysis: FileAnalysis, name: str) -> str:
    return f"{analysis.file}:{name}"


def _add_symbol_nodes(graph: CodeGraph, analysis: FileAnalysis) -> None:
    for sym in analysis.symbols:
        loc = sym.location
        graph.add_node(
            GraphNode(
                id=_qualified_id(analysis, sym.name),
                label=sym.name,
                kind=sym.kind,
                file=analysis.file,
                start_byte=loc.start_byte if loc else 0,
                end_byte=loc.end_byte if loc else 0,
            )
        )


def _add_import_edges(graph: CodeGraph, analysis: FileAnalysis) -> None:
    for imp in analysis.imports:
        for name in imp.names:
            graph.add_edge(
                GraphEdge(
                    source=_qualified_id(analysis, analysis.file),
                    target=name,
                    relation="imports",
                )
            )


def build(analysis: FileAnalysis) -> CodeGraph:
    """Build a graph for a single file (intra-file edges only)."""
    graph = CodeGraph()
    _add_symbol_nodes(graph, analysis)
    _add_import_edges(graph, analysis)

    for dep in analysis.dependencies:
        graph.add_edge(
            GraphEdge(
                source=_qualified_id(analysis, dep.source),
                target=_qualified_id(analysis, dep.target),
                relation=dep.relation,
            )
        )
    return graph


def _resolve_targets(analysis: FileAnalysis, callee: str, symbol_index: dict[str, list[str]]) -> list[str]:
    """Resolve a call target to qualified node ids across all analyses.

    Prefers a same-file symbol; otherwise returns every candidate (conservative
    may-analysis for ambiguous names). Falls back to the legacy same-file id
    when the callee is not a declared symbol anywhere.
    """
    same = _qualified_id(analysis, callee)
    candidates = symbol_index.get(callee, [])
    if same in candidates:
        return [same]
    return candidates or [same]


def build_from_reports(analyses: list[FileAnalysis]) -> CodeGraph:
    """Build a cross-file graph.

    Symbol nodes are file-qualified (``file:name``). Call edges are resolved
    against the combined symbol table so dependencies can point into other
    files; ambiguous names produce edges to all candidates.
    """
    graph = CodeGraph()

    symbol_index: dict[str, list[str]] = {}
    for a in analyses:
        _add_symbol_nodes(graph, a)
        _add_import_edges(graph, a)
        for sym in a.symbols:
            symbol_index.setdefault(sym.name, []).append(_qualified_id(a, sym.name))

    for a in analyses:
        for dep in a.dependencies:
            for target in _resolve_targets(a, dep.target, symbol_index):
                graph.add_edge(
                    GraphEdge(
                        source=_qualified_id(a, dep.source),
                        target=target,
                        relation=dep.relation,
                    )
                )
    return graph
