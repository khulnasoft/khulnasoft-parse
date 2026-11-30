from typing import Any, Optional

from src.ai.explain import generate_explanation, summarize
from src.contracts.types import FileAnalysis, QueryResult
from src.graph.traversal import find_paths, forward_lookup, impact_analysis, reverse_lookup
from src.index.workspace import WorkspaceIndex
from src.query.engine import QueryEngine
from src.watch.incremental_parser import IncrementalParser

from .context import AnalysisContext
from .pipeline import AnalyzeStep, GraphStep, NormalizeStep, ParseStep, Pipeline


class SystemKernel:
    """Central orchestrator — every CLI command flows through this."""

    def __init__(self, workspace: Optional[WorkspaceIndex] = None):
        self.workspace = workspace or WorkspaceIndex()
        self.pipeline = (
            Pipeline().add_step(ParseStep()).add_step(NormalizeStep()).add_step(AnalyzeStep()).add_step(GraphStep())
        )
        self._incremental = IncrementalParser(self.workspace)

    def analyze(self, filepath: str, library: Optional[str] = None, index: bool = True) -> AnalysisContext:
        ctx = AnalysisContext(filepath=filepath, library=library)

        cached = self.workspace.get(filepath)
        if cached:
            ctx.analysis = cached
            ctx.language = cached.language
            ctx.filepath = cached.file
            graph_ctx = AnalysisContext(filepath=filepath)
            graph_ctx.analysis = cached
            GraphStep().execute(graph_ctx)
            ctx.graph = graph_ctx.graph
            return ctx

        ctx = self.pipeline.run(ctx)
        if index and not ctx.has_error() and ctx.analysis:
            self.workspace.index_file(filepath, ctx.analysis)
        return ctx

    def parse_source(self, filepath: str, library: Optional[str] = None) -> AnalysisContext:
        """Fresh parse + normalize without semantic analysis or caching.

        Use for output modes that need the raw AST (``parse -o ast|normalized|sexp``,
        ``inspect --mode ast``) — cached ``FileAnalysis`` does not contain the AST.
        """
        ctx = AnalysisContext(filepath=filepath, library=library)
        pipeline = Pipeline().add_step(ParseStep()).add_step(NormalizeStep())
        return pipeline.run(ctx)

    def tags(self, filepath: str, library: Optional[str] = None, queries_dir: Optional[str] = None) -> dict:
        """Run the ``.scm`` tag-query corpus over a file (ARCH-002).

        Returns ``{file, symbols, references, queries, warnings, error}``.
        """
        from pathlib import Path

        from src.query.scm import tags_for_source

        try:
            source = Path(filepath).read_bytes()
        except OSError as e:
            from src.contracts.version import SCHEMA_VERSION

            return {
                "file": filepath,
                "schema_version": SCHEMA_VERSION,
                "symbols": [],
                "references": [],
                "queries": [],
                "warnings": [],
                "error": str(e),
            }
        return tags_for_source(
            source, filepath, library=library, queries_dir=Path(queries_dir) if queries_dir else None
        )

    def analyze_incremental(self, filepath: str, library: Optional[str] = None) -> Optional[FileAnalysis]:
        def _parse(fp: str) -> FileAnalysis:
            ctx = self.analyze(fp, library=library)
            if ctx.analysis:
                return ctx.analysis
            raise RuntimeError(ctx.error or "unknown error")

        return self._incremental.parse_if_changed(filepath, _parse)

    def query(self, filepath: str, intent: str, library: Optional[str] = None) -> QueryResult:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.analysis:
            return QueryResult(intent=intent, count=0, error=ctx.error)
        qe = QueryEngine(ctx.analysis, graph=ctx.graph)
        return qe.query(intent)

    def query_symbol(self, filepath: str, name: str, library: Optional[str] = None) -> QueryResult:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.analysis:
            return QueryResult(intent=f"symbol:{name}", count=0, error=ctx.error)
        qe = QueryEngine(ctx.analysis, graph=ctx.graph)
        return qe.by_symbol(name)

    def query_tag(self, filepath: str, tag: str, library: Optional[str] = None) -> QueryResult:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.analysis:
            return QueryResult(intent=f"tag:{tag}", count=0, error=ctx.error)
        qe = QueryEngine(ctx.analysis, graph=ctx.graph)
        return qe.by_tag(tag)

    def explain(
        self,
        filepath: str,
        mode: str = "explain",
        api_key: Optional[str] = None,
        library: Optional[str] = None,
        include_graph: bool = True,
    ) -> str:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.analysis:
            return f"Error: {ctx.error}"

        graph = ctx.graph if include_graph else None
        return generate_explanation(ctx.analysis, mode=mode, api_key=api_key, graph=graph)

    def summarize(self, filepath: str, library: Optional[str] = None) -> str:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.analysis:
            return f"Error: {ctx.error}"
        return summarize(ctx.analysis)

    @staticmethod
    def _run_traversal(graph, symbol: str, traversal: str, target: Optional[str]) -> dict:
        if traversal == "reverse":
            return {"symbol": symbol, "results": reverse_lookup(graph, symbol)}
        elif traversal == "impact":
            return impact_analysis(graph, symbol)
        elif traversal == "path" and target:
            return {"symbol": symbol, "target": target, "paths": find_paths(graph, symbol, target)}
        else:
            return {"symbol": symbol, "results": forward_lookup(graph, symbol)}

    def graph_traverse(
        self,
        filepath: str,
        symbol: str,
        traversal: str = "forward",
        target: Optional[str] = None,
        library: Optional[str] = None,
    ) -> dict:
        ctx = self.analyze(filepath, library=library)
        if ctx.has_error() or not ctx.graph:
            return {"error": ctx.error or "No graph available"}
        return self._run_traversal(ctx.graph, symbol, traversal, target)

    def workspace_analyses(self, refresh: bool = True) -> tuple:
        """Freshness-checked analyses for all indexed files.

        ``WorkspaceIndex.get`` verifies mtime+size+schema version, so files
        edited since indexing are re-analyzed (and re-indexed) when
        ``refresh`` is true; deleted files drop out of the result.
        Returns ``(analyses, refreshed_count)``.
        """
        analyses = []
        refreshed = 0
        for fp in self.workspace.list_indexed_files():
            stored = self.workspace.get(fp)
            if stored is not None:
                analyses.append(stored)
                continue
            if not refresh:
                continue
            try:
                ctx = self.analyze(fp)
            except Exception:
                continue
            if ctx.analysis:
                analyses.append(ctx.analysis)
                refreshed += 1
        return analyses, refreshed

    def workspace_traverse(self, symbol: str, traversal: str = "forward", target: Optional[str] = None) -> dict:
        """Traverse the cross-file graph built from all indexed files."""
        from src.graph.builder import build_from_reports

        analyses, refreshed = self.workspace_analyses()
        if not analyses:
            return {"error": "No indexed files — run 'report' or analyze files first"}
        graph = build_from_reports(analyses)
        result = self._run_traversal(graph, symbol, traversal, target)
        result["indexed_files"] = len(analyses)
        result["refreshed_files"] = refreshed
        return result

    @staticmethod
    def _ignore_spec(root) -> "Any | None":
        try:
            import pathspec
        except ImportError:
            return None
        patterns = []
        for gi in root.rglob(".gitignore"):
            try:
                patterns.extend(gi.read_text().splitlines())
            except OSError:
                continue
        if not patterns:
            return None
        gitignore_spec = getattr(pathspec, "GitIgnoreSpec", None)
        if gitignore_spec is not None:
            return gitignore_spec.from_lines(patterns)
        return pathspec.PathSpec.from_lines("gitwildmatch", patterns)

    def iter_source_files(self, target_dir: str):
        """Yield parseable files under *target_dir*, skipping hidden dirs and gitignored paths."""
        from pathlib import Path

        root = Path(target_dir)
        extensions = {
            ".py",
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
            ".go",
            ".rb",
            ".java",
            ".rs",
            ".c",
            ".h",
            ".cpp",
            ".cxx",
            ".cc",
            ".hpp",
            ".cs",
            ".kt",
            ".php",
            ".swift",
            ".vue",
            ".dart",
            ".sh",
            ".bash",
            ".html",
            ".proto",
        }
        spec = self._ignore_spec(root) if root.is_dir() else None
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            try:
                rel = f.relative_to(root)
            except ValueError:
                rel = f
            if any(part.startswith(".") for part in rel.parts):
                continue
            if spec is not None and spec.match_file(str(rel)):
                continue
            if f.suffix.lower() in extensions:
                yield f

    def report(self, target_dir: str, library: Optional[str] = None) -> dict:
        from src.graph.builder import build_from_reports

        analyses = []
        indexed = []
        errors = []
        for f in self.iter_source_files(target_dir):
            fp = str(f)
            try:
                ctx = self.analyze(fp, library=library, index=False)
                if ctx.analysis:
                    analyses.append(ctx.analysis)
                    indexed.append((fp, ctx.analysis))
                else:
                    errors.append({"file": fp, "error": ctx.error or "no analysis produced"})
            except Exception as e:
                errors.append({"file": fp, "error": str(e)})

        if indexed:
            self.workspace.index_many(indexed)

        result = {
            "target": target_dir,
            "files_analyzed": len(analyses),
            "files_failed": len(errors),
            "errors": errors[:100],
        }
        g = build_from_reports(analyses)
        result["graph"] = {
            "nodes": [{"id": n.id, "label": n.label, "kind": n.kind} for n in g.nodes],
            "edges": [{"source": e.source, "target": e.target, "relation": e.relation} for e in g.edges],
        }
        return result
