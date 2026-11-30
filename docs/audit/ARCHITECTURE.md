# Architecture & Structure Analysis

## Current structure

```
├── parse                     # 63MB Linux x86-64 ELF binary (gitignored; downloaded)
├── download_parse.sh         # release-artifact fetcher — no platform/checksum handling
├── queries/*.scm             # 46 tree-sitter tag queries (consumed by Go binary only)
├── test_files/ goldens/      # 17 fixtures + golden outputs (binary track)
├── tests/parse_test.py       # smoke harness; skips without LANGUAGE_SO/binary
├── examples/parse_example.py # tree-sitter helpers — imported BY src/ (inversion)
└── src/
    ├── cli/main.py           # argparse; inline cmd_* handlers (the real CLI)
    ├── cli/commands/         # DEAD duplicate layer: parse/inspect/report/ai reimplement main.py
    ├── kernel/               # orchestrator.py (SystemKernel), pipeline.py, context.py
    ├── core/                 # parser.py (ASTNode/ParseResult/BaseParser), ast_normalizer.py,
    │                         #   ast_util.py (duplicate helpers), tree_sitter_utils.py
    ├── semantic/             # analyzer.py (symbols/deps/imports/complexity), tagger.py, schema.py (aliases)
    ├── graph/                # relations.py (GraphNode/Edge/CodeGraph), builder.py,
    │                         #   traversal.py, exporter.py (json/d3/gexf)
    ├── query/                # intent_map.py (8 intents), engine.py (QueryEngine)
    ├── index/                # store.py (SQLite), cache.py (dict FIFO), workspace.py
    ├── watch/                # file_watcher.py, incremental_parser.py — unreachable from CLI
    ├── ai/                   # engine.py (OpenAI + dry-run), explain.py, prompts.py
    └── contracts/            # types.py (dataclasses), interfaces.py — DEAD (no implementations)
```

## Runtime architecture (as built)

```
CLI main.py ──► SystemKernel.analyze()
                  ├─ WorkspaceIndex.get()          # memory cache → SQLite (.parse/index.db)
                  │     ⚠ no mtime/freshness check → stale results (ISSUE B2)
                  ├─ Pipeline: ParseStep → NormalizeStep → AnalyzeStep → GraphStep
                  │     └─ ParseStep imports examples.parse_example (layering inversion)
                  ├─ workspace.index_file()        # cache.set + store.store (per-file commit)
                  └─ cached path returns ctx WITHOUT parse_result/normalized_nodes
                        → parse -o ast prints {} (ISSUE B3)
```

## Strengths

- Sensible package boundaries and dependency direction (`cli → kernel → {core, semantic, graph, query, index, ai, watch} → contracts`).
- `contracts/types.py` is a clean, serializable shared model (`FileAnalysis`, `Symbol`, `DependencyEdge`, `ImportEdge`, `QueryResult`).
- Pipeline abstraction is minimal and readable (`kernel/pipeline.py`).
- `AnalysisContext` carries intermediate artifacts cleanly — except the `_library` smuggle via `ctx.__dict__` (`orchestrator.py:33`, `pipeline.py:43`).

## Structural problems

| # | Problem | Evidence | Impact |
|---|---|---|---|
| S1 | Parallel dead command layer | `cli/commands/{parse,inspect,report,ai}.py` (~400 LOC) never invoked; only `diff` delegates (`main.py:12`) | Guaranteed logic drift — already visible (`commands/report.py` prints `SKIP`; `kernel.report` swallows errors silently) |
| S2 | `examples/` is a production dependency | `pipeline.py:30`, all `commands/*.py` do `from examples.parse_example import get_language, _make_parser` | Inverted layering; breaks if examples move; helpers belong in `src/core/` |
| S3 | Dead modules | `contracts/interfaces.py` (6 ABCs, zero implementations), `watch/*` (no `watch` subcommand), `graph/exporter.py::to_gexf`, `query/intent_map.py::match_intents`, `graph/traversal.py::subgraph`, `index/workspace.py::search_by_*` | ~25% of `src/` is unreachable; misleads readers and reviewers |
| S4 | Graph is per-file only | `builder.py:5-35` qualifies every node `file:name` and every call target with the *same* file | "Dependency graph", "impact analysis", "reverse lookup" cannot represent a single cross-file edge; `report --graph` is cosmetic |
| S5 | Duplicated ad-hoc language maps | `{"js": "javascript", ...}` copy-pasted in `pipeline.py`, `commands/{parse,inspect,diff,report,ai}.py`, `examples/parse_example.py` | Already drifting; no registry for the ~20 languages the `.scm` corpus covers |
| S6 | Cache has no freshness contract | `workspace.get()` → `store.load()` with no mtime/size/hash | Wrong answers persist across edits and across processes (SQLite DB survives runs) |
| S7 | Private-attribute context passing | `ctx.__dict__["_library"]` | Brittle; breaks under `__slots__` or refactors |
| S8 | No packaging metadata | No `pyproject.toml`/`requirements.txt`/`setup.py` | Undeclared deps (`tree-sitter`, `tree_sitter_*`, optional `openai`); Python ≥3.10 floor undeclared (PEP 604 unions crash 3.9) |

## Proposed direction (incremental, not a rewrite)

Keep the layered skeleton; fix contracts, then let the Python engine absorb the `.scm` corpus so the Go binary becomes optional.

```
src/
├── cli/main.py               # single command layer (delete commands/ or make it THE layer)
├── core/
│   ├── languages.py          # NEW: single extension→tree_sitter module registry (~20 langs)
│   ├── parser.py, ast_normalizer.py, tree_sitter_utils.py
│   └── queries.py            # NEW: run queries/*.scm via Language.query (replaces Go binary path)
├── semantic/  graph/  query/ ai/     # as today, minus dead code
├── index/
│   ├── store.py              # + mtime/size columns; batch commits; exact tag matching
│   ├── cache.py              # freshness-aware get()
│   └── workspace.py          # cross-file symbol table for graph resolution
└── kernel/                   # orchestrator: analyze() returns complete ctx on cache hit
```

**What moves:** `get_language`/`_make_parser` → `src/core/languages.py`. **What merges:** the two command implementations into one. **What is deleted:** `commands/{parse,inspect,report,ai}.py`, `contracts/interfaces.py`, `watch/` (or wire it — see ROADMAP Phase 3), `to_gexf`, `match_intents`, `subgraph`, `search_by_*` unless exposed. **What stays:** contracts, pipeline shape, semantic analyzer, traversal algorithms.

**Migration:** Phase-wise per ROADMAP.md — correctness first (cache/context), then dead-code removal, then cross-file graph, then optional `.scm`-in-Python unification.
