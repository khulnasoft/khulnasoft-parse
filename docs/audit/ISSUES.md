# Issues, Bugs & Technical Debt

Severity: Critical / High / Medium / Low. Confidence: Confirmed (reproduced or directly read) / Likely / Potential.

> **Resolution status (2026-11-30 implementation session):** B1 ✅ fixed (pyproject `requires-python>=3.10`) · B2 ✅ fixed (mtime+size+version freshness) · B3 ✅ fixed (`parse_source` for AST modes) · B4 ✅ fixed (cross-file resolution in `build_from_reports` + `--workspace` traverse) · B5 ✅ fixed (diff rewritten on Python AST path) · B6 ✅ fixed (`iter_source_files` + error surfacing + batch commits) · B7 ✅ fixed (`graph_edges` now returned in `QueryResult`, deduped) · B8 ✅ fixed (`type@start_byte` names) · B9 ◐ mitigated (`sys.setrecursionlimit(50000)` at CLI entry; full iterative walkers still deferred — no observed failure) · B10 ✅ fixed (LIKE escaping; substring semantics retained) · B11 ✅ fixed (Python-style visibility) · B12 ✅ fixed (`max_paths=100`) · B13 ✅ fixed (set-backed dedup) · B14 ✅ fixed (`AnalysisContext.library`) · B15 ✅ resolved (deleted) · B16 ✅ fixed (200-item payload cap) · B17 ⏸️ deferred (`PARSE_INDEX_DB` override exists)
>
> **New issues found & fixed during implementation:** kind-tags never assigned (`tag_symbol` checked raw node types but received `sym.kind`) — fixed in `tagger.py`; missing analysis schema version let logic changes serve stale cached analyses — fixed via `ANALYSIS_SCHEMA_VERSION`.

## Confirmed defects

### B1 — Python < 3.10 hard crash — HIGH / Confirmed
- **Location:** `src/graph/traversal.py:102` (`dict[str, list[str]] | set[str]`), `src/semantic/analyzer.py` (`str | None`), `src/index/store.py` (`str | None`), `src/ai/explain.py` (`str | None`)
- **Evidence:** `python3.9 -m src.cli.main ...` → `TypeError: unsupported operand type(s) for |: 'types.GenericAlias' and 'types.GenericAlias'` at import time.
- **Impact:** Entire Python CLI unusable on Python ≤3.9; floor is undocumented (no `pyproject.toml`).
- **Fix:** Declare `requires-python = ">=3.10"` in packaging; optionally switch annotations to `Optional`/`Union` for wider compat.

### B2 — Stale cache: edits never re-analyzed — HIGH / Confirmed (reproduced)
- **Location:** `src/index/workspace.py:24-31` (`get` → `store.load`), `src/kernel/orchestrator.py:34-48` (`analyze` cache path), `src/index/store.py` (`files` table has no mtime column)
- **Evidence:** Parsed `/tmp/x.py` (8 symbols), appended `def newfunc(): pass`, re-ran `parse -o semantic` → still 8 symbols. `.parse/index.db` persists across processes.
- **Impact:** Every command (`parse`, `inspect`, `ai`, `report`) silently returns stale analysis after any edit. `IncrementalParser` has mtime logic but is bypassed (only reachable via uncalled `analyze_incremental`).
- **Fix:** Store `mtime`+`size` (or content hash) in `files`; validate in `WorkspaceIndex.get()`; invalidate on mismatch.

### B3 — Empty output on cache hit — HIGH / Confirmed (reproduced)
- **Location:** `src/kernel/orchestrator.py:36-45` (cache path sets only `analysis`, `language`, `filepath`, `graph`) vs `src/cli/main.py:17-33`
- **Evidence:** After one `parse -o semantic` run, `parse test_files/test.py -o ast` prints `{}`; `-o normalized` would print `[]`; `-o sexp` prints nothing.
- **Impact:** Primary AST output modes are broken for any previously-indexed file — i.e., almost always after first use.
- **Fix:** On cache hit, either re-parse for AST modes or store enough in cache to reconstruct; simplest: bypass cache when `parse_result`/`normalized_nodes` are required.

### B4 — Cross-file graph impossible — HIGH / Confirmed (by construction)
- **Location:** `src/graph/builder.py:5-35`
- **Evidence:** `_qualified_id(analysis, name)` = `"file:name"`; call-edge targets are qualified with the *same* file (`_qualified_id(analysis, dep.target)`), so every "calls" edge is intra-file by construction. `build_from_reports` concatenates per-file graphs without resolving cross-file targets.
- **Impact:** `inspect --mode traverse --traverse impact|reverse|path`, `report` graph output, and `QueryEngine` stage-2 cannot represent real cross-file dependencies — the product's headline feature.
- **Fix:** Resolve call targets against a workspace symbol table (see SUGGESTIONS R8).

### B5 — `diff` command likely broken — MEDIUM / Likely
- **Location:** `src/cli/commands/diff.py:22-40` (`_parse_sexp` regex `^\((\w+)\s+\[.*?\]\s+\[.*?\]\s+"(.*?)"\)$`)
- **Evidence:** Golden files show the binary emits a custom text/tag format, not this bracketed sexp shape; the bundled `parse` is a Linux ELF and cannot execute on the macOS dev host, so the real stdout format is unverified.
- **Impact:** `parse diff` probably fails or produces meaningless diffs (positions are all `0`, leaf-only text comparison).
- **Fix:** Verify actual `./parse -file` output; if unusable, implement diff over the Python `ASTNode` path; handle `OSError` (exec format) not just `FileNotFoundError`.

### B6 — `report` scans hidden dirs, swallows all errors — MEDIUM / Confirmed
- **Location:** `src/kernel/orchestrator.py:104-135`
- **Evidence:** `Path(target).rglob("*")` includes `.git`, `node_modules`, dotdirs; `except Exception: pass` discards every failure; per-file `index_file` → `store()` commits per file.
- **Impact:** Slow, noisy-invisible runs; users cannot tell which files failed.
- **Fix:** Respect `.gitignore`/hidden dirs (`pathspec`); collect and return per-file errors; batch store commits.

### B7 — QueryEngine "stage 2" is dead code — MEDIUM / Confirmed
- **Location:** `src/query/engine.py:38-47`
- **Evidence:** `graph_edges` is populated then never included in the returned `QueryResult`.
- **Impact:** Advertised "2-stage: intent → filters → graph traversal" performs no traversal.
- **Fix:** Include relevant edges in `QueryResult.matches`/new field, or delete the stage and fix docs.

### B8 — Anonymous symbols collide in graph — MEDIUM / Likely
- **Location:** `src/semantic/analyzer.py` (`name=n.name or n.type`), `src/graph/builder.py:15`, `relations.py:33-40` (`add_node` dedups by id)
- **Evidence:** Multiple anonymous functions/classes in one file → identical node id `"file:function_declaration"`; dedup silently drops all but one.
- **Fix:** Include `start_byte` in node id (e.g., `file:name@byte`).

### B9 — Recursion-depth crashes on deep ASTs — MEDIUM / Potential
- **Location:** `src/core/tree_sitter_utils.py:4` (`ts_node_to_astnode`), `ast_normalizer.py` (`_normalize_node`, `node_to_dict`), `ast_util.py:to_sexp`, `semantic/analyzer.py` walkers are iterative (good)
- **Impact:** `RecursionError` on deeply nested real-world expressions; whole-AST dict materialization is also a memory ceiling.
- **Fix:** Convert hot recursive paths to iterative; document/guard depth.

### B10 — LIKE-based search false positives — LOW / Confirmed
- **Location:** `src/index/store.py:64-78` (`search_by_tag`, `search_by_name`)
- **Evidence:** `tags LIKE '%auth%'` matches `authentication`/`oauth`; `%`/`_` in user input unescaped. Functions unreachable from CLI today.
- **Fix:** Store tags normalized (one row per tag) or match JSON exactly; escape LIKE metacharacters.

### B11 — Visibility heuristic semantics wrong — LOW / Confirmed
- **Location:** `src/semantic/analyzer.py:30-38`
- **Evidence:** Python `_x` → "private" (convention: protected), `__x` → "protected" (convention: private-mangled); applied uniformly across languages.
- **Fix:** Per-language rules or drop the field to `unknown` when unsure.

### B12 — `find_paths` exponential enumeration — LOW / Confirmed
- **Location:** `src/graph/traversal.py:32-61`
- **Evidence:** Enumerates *all* simple paths to `max_depth=10`; per-path cycle check prevents infinite loops but not combinatorial blowup.
- **Fix:** Cap result count; offer BFS shortest-path variant.

### B13 — O(n²) graph dedup — LOW / Confirmed
- **Location:** `src/graph/relations.py:33-40`
- **Evidence:** `add_node`/`add_edge` linearly scan existing lists per insert.
- **Impact:** Quadratic on large `report` runs.
- **Fix:** Set-backed `seen` ids alongside lists.

### B14 — `_library` smuggled through `__dict__` — LOW / Confirmed
- **Location:** `src/kernel/orchestrator.py:33`, `src/kernel/pipeline.py:43`
- **Fix:** Add `library: Optional[str]` field to `AnalysisContext`.

### B15 — `to_gexf` unused + unescaped XML — LOW / Confirmed
- **Location:** `src/graph/exporter.py:26-40` — `id`/`label` interpolated raw; function has no callers.
- **Fix:** Delete or XML-escape.

### B16 — AI payload unbounded; docstrings are injection surface — LOW / Confirmed
- **Location:** `src/ai/engine.py:26-51`, `orchestrator.py:67-77`
- **Evidence:** Full symbol/dependency/edge dump sent to OpenAI; `impact_analysis` on `analysis.symbols[0]` (arbitrary first symbol).
- **Fix:** Truncate/summarize payload; treat file-derived strings as untrusted data in prompts; pick impact target deliberately or omit.

### B17 — `.parse/index.db` written to CWD — INFO / Confirmed
- **Location:** `src/index/store.py:8-9` (`Path.cwd() / ".parse" / "index.db"`)
- **Impact:** Surprising side effect in whatever directory the CLI runs from (gitignored, but still).
- **Fix:** Default under user cache dir or require explicit `--index` path.

## Dead / unreachable code inventory — RESOLVED 2026-11-30

| Item | Location | Disposition |
|---|---|---|
| `commands/parse.py`, `inspect.py`, `report.py`, `ai.py` | `src/cli/commands/` | ✅ Deleted (~400 LOC) |
| `contracts/interfaces.py` | `src/contracts/` | ✅ Deleted |
| `watch/file_watcher.py`, `watch/incremental_parser.py` | `src/watch/` | ✅ Wired — `parse watch` command added (`incremental_parser` still internal-only) |
| `to_gexf` | `graph/exporter.py` | ✅ Deleted (unused, unescaped) |
| `match_intents` | `query/intent_map.py` | ✅ Deleted |
| `subgraph` | `graph/traversal.py` | ✅ Deleted |
| `search_by_tag`, `search_by_name` | `index/workspace.py` | ✅ Exposed via `inspect --mode search` |
| `list_indexed_files`, `is_parseable` | `index/workspace.py` | ✅ Used internally (`workspace_analyses`, report) |
| `ast_util.normalize` | `src/core/ast_util.py` | ✅ Deleted (name-collision duplicate) |

## Technical debt summary — post-implementation

| Debt | Status |
|---|---|
| Cache/context correctness (B2, B3) | ✅ Fixed + regression-tested |
| No packaging / Python floor (B1) | ✅ `pyproject.toml` |
| `diff` viability (B5) | ✅ Rewritten on Python AST path |
| Dead code removal (~500 LOC) | ✅ Done |
| `examples/`→`src/` dependency inversion | ✅ `src/core/languages.py` |
| Five duplicated language-map dicts | ✅ Single `EXTENSION_MAP` registry |
| Cross-file graph capability (B4) | ✅ Implemented (`build_from_reports` + `--workspace`) |
| Report error surfacing + gitignore respect (B6) | ✅ Done |
| Watch subsystem | ✅ Wired to `parse watch` |
| O(n²) graph dedup, LIKE search, path explosion | ✅ Fixed; recursion (B9) deferred — no observed failure |
| Duplicate CI workflows | ✅ Consolidated; pytest + ruff + mypy added |
| mypy debt (49 errors) | ✅ All fixed — `mypy src/` clean, enforced in CI |
| QueryEngine stage-2 dead computation (B7) | ✅ `graph_edges` now returned in `QueryResult` (deduped) |
| Review-artifact docs at root | ⏸ Deferred (P3) — user docs left in place |
| `.scm` queries in Python path | ✅ Done — `src/query/scm.py` + `parse -o tags`/`inspect -m tags` (ARCH-002); corpus shipped in wheels (DX-004); **lineage output implemented** (span-containment, golden-parity verified) |
| Workspace-graph freshness (G-03) | ✅ `workspace_analyses` re-validates mtime/size and re-analyzes stale entries |
| Release-pipeline checksums | ⬜ Open — needs release infra (G-02) |
