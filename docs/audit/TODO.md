# Audit Implementation TODO

> Source: codebase audit (docs/audit/*)
> Last updated: 2026-11-30 (implementation session)
> Status: Active

## Priority Legend

- P0: Critical — security, data integrity, broken core functionality
- P1: High — major issues and important capabilities
- P2: Medium — meaningful quality and maintainability improvements
- P3: Low — optional enhancements and polish

## Status Legend

- [ ] TODO
- [~] IN_PROGRESS
- [x] DONE
- [-] BLOCKED
- [!] NEEDS_REVIEW

## P0 — Critical

- [x] BUG-001 — Fix cache freshness and cache-hit context completeness
  - Category: Bug / Data integrity
  - Evidence: `src/index/store.py` (no mtime column), `src/index/workspace.py`, `src/kernel/orchestrator.py`; reproduced pre-fix: appended function → still 8 symbols; `parse -o ast` → `{}` on second run
  - Solution implemented: `files` table gained `mtime`/`size`/`version` columns (self-migrating via `PRAGMA table_info` + `ALTER TABLE`); `WorkspaceIndex.get()` stats the file and only serves cache/DB rows matching mtime+size+`ANALYSIS_SCHEMA_VERSION`; AST-output modes (`parse -o ast|normalized|sexp`, `inspect --mode ast`) now use new `kernel.parse_source()` which always parses fresh; `AnalysisContext.library` field replaces `__dict__` smuggle
  - Validation: reproduced scenario now yields 9 symbols after edit; `parse -o ast` emits full AST while indexed; `tests/test_kernel.py::test_analyze_reflects_file_edits`, `test_store_load_requires_matching_mtime`, `test_parse_ast_output_not_empty_when_indexed` pass
  - Source: ISSUES B2, B3 · SUGGESTIONS R1 · **DONE 2026-11-30**

- [x] DX-001 — Add `pyproject.toml` with `requires-python>=3.10` and declared deps
  - Solution implemented: `pyproject.toml` (setuptools backend, `src*` namespace packages, `parse` console script, per-language extras + `all-langs` + `ai` + `dev`, ruff/pytest config)
  - Validation: `pip install -e .` in clean venv; `parse --help` works
  - Source: ISSUES B1 · SUGGESTIONS R2 · **DONE 2026-11-30**

- [x] BUG-002 — Fix or remove `diff` command
  - Solution implemented: rewrote `src/cli/commands/diff.py` — removed unverifiable `./parse` binary + fragile `_parse_sexp` regex; diff now runs on the Python `ASTNode` path via `kernel.parse_source` + `difflib.SequenceMatcher` child matching (added/removed/modified with paths, types, byte ranges); handles `OSError`/missing files cleanly
  - Validation: identical files → 0 diffs; appended statement → exactly 1 added node; missing file → clean stderr + exit 1; unit tests in `test_ast_diff_*`
  - Source: ISSUES B5 · SUGGESTIONS R3 · **DONE 2026-11-30**

## P1 — High

- [x] ARCH-001 — Remove dead code and fix layering inversion
  - Solution implemented: deleted `cli/commands/{parse,inspect,report,ai}.py` (~400 LOC, never invoked), `contracts/interfaces.py`, `to_gexf`, `match_intents`, `subgraph`, `ast_util.normalize`; created `src/core/languages.py` (`EXTENSION_MAP` ~40 suffixes, `LANGUAGE_ALIASES`, `language_for_path`, `normalize_language_name`, `get_language`, `make_parser`); `examples/parse_example.py` now re-exports for backward compat; `pipeline.py` no longer imports from `examples/`
  - Validation: all CLI commands smoke-tested; ruff clean; 15 tests pass
  - Source: ARCHITECTURE S1–S5, S7 · SUGGESTIONS R5 · **DONE 2026-11-30**

- [x] FEAT-001 — Make graph cross-file-aware
  - Solution implemented: `build_from_reports` now builds a combined symbol index and resolves call targets across files (same-file preference → unique/ambiguous external candidates → legacy fallback); `kernel.workspace_traverse()` + `inspect --mode traverse --workspace` traverse the indexed cross-file graph; `inspect` file arg now optional for workspace modes
  - Validation: `/tmp/xfile` fixture — `report` produced edge `b.py:main → a.py:helper`; `impact` on `helper` lists `b.py:main`; 3 new unit tests
  - Source: ISSUES B4, B8 · SUGGESTIONS R6 · **DONE 2026-11-30**

- [x] BUG-003 — Fix `report` command
  - Solution implemented: `iter_source_files()` skips hidden dirs/files and `.gitignore` matches (`pathspec`, graceful fallback); per-file errors collected into `errors[]` (capped 100) with `files_failed` count; `analyze(index=False)` + `workspace.index_many()` batch commits; extension set unified with `languages.EXTENSION_MAP`
  - Validation: `report test_files` → `files_analyzed: 2, files_failed: 14` with explicit `No module named 'tree_sitter_*'` errors; `report .` skips `.git`/`.parse`
  - Source: ISSUES B6 · SUGGESTIONS R7 · **DONE 2026-11-30**

- [x] SEC-001 — Harden `download_parse.sh`
  - Solution implemented: `uname` OS/arch detection (linux|darwin × amd64|arm64, fails closed); prefers `parse-<os>-<arch>.gz` asset, falls back to legacy `parse.gz` with warning; verifies `parse.sha256` when published (shasum/sha256sum)
  - Residual: platform assets + checksums must be published by the release pipeline — script warns and proceeds when absent (documented limitation)
  - Validation: `bash -n` clean; detection logic reviewed (full run not executed to avoid overwriting local binary)
  - Source: ISSUES security · SUGGESTIONS R8 · **DONE 2026-11-30**

- [x] TEST-001 — pytest suite for `src/`
  - Solution implemented: `tests/test_kernel.py` — 15 tests covering cache freshness, store mtime/version gating, AST-mode independence, diff unit tests, graph traversal, cross-file resolution (incl. ambiguity + same-file preference), language registry, gitignore-aware scanning; `conftest.py` for sys.path
  - Validation: `pytest` 15/15 pass; wired into `parse-ci.yml`
  - Source: SUGGESTIONS R10 · **DONE 2026-11-30**

## P2 — Medium

- [x] FEAT-002 — Wire `src/watch/` into CLI
  - Solution implemented: `parse watch <dir> [--interval]` subcommand using `FileWatcher` + `kernel.analyze` (freshness-checked)
  - Validation: live test — file edit detected, re-analyzed, symbol count printed
  - Source: GAP_ANALYSIS · SUGGESTIONS R9 · **DONE 2026-11-30**

- [x] DX-002 — Expose index search via CLI
  - Solution implemented: `inspect --mode search --query <name>` / `--query "tag:<tag>"` (workspace-wide, file arg optional)
  - Validation: `search --query helper` returns matching file+symbols
  - Source: SUGGESTIONS R12 · **DONE 2026-11-30**

- [x] PERF-001 — Performance hygiene (partial)
  - Done: `CodeGraph` set-backed O(1) dedup; `find_paths` `max_paths=100` cap; LIKE-metachar escaping (`ESCAPE '\'`) in store search
  - Deferred: iterative AST walkers (B9 recursion) — no evidence of real-world failure yet; revisit if deep-AST crashes reported
  - Source: ISSUES B9, B10, B12, B13 · SUGGESTIONS R13 · **DONE 2026-11-30 (partial — recursion deferred)**

- [x] BUG-004 — Symbol naming/visibility heuristics
  - Done: anonymous symbols get unique `type@start_byte` names (graph id collisions fixed); `_classify_visibility` aligned to Python convention (`__x`→private, `_x`→protected, `__x__`→public)
  - Source: ISSUES B8, B11 · SUGGESTIONS R15 · **DONE 2026-11-30**

- [x] FEAT-003 — Bound AI payloads
  - Done: `_MAX_ITEMS=200` truncation for symbols/deps/imports/graph nodes+edges with `truncated` counts in payload
  - Source: ISSUES B16 · SUGGESTIONS R11 · **DONE 2026-11-30**

- [x] DOC-001 — README accuracy + CI consolidation
  - Done: README feature table/quick-start/commands/languages/testing corrected to match implementation; deleted duplicate `.github/workflows/ci.yml`; `parse-ci.yml` now installs package (`pip install -e .[python,javascript,typescript,go,dev]`), runs golden tests, `parse_test.py`, `pytest`, and `ruff check`
  - Deferred: consolidating root review-artifact docs (`CODE_REVIEW.md`, `REVIEW_COMPLETION_REPORT.md`, etc.) into `docs/` — left in place to avoid deleting user documents without review
  - Source: SUGGESTIONS R14 · **DONE 2026-11-30 (partial)**

## P3 — Low / Deferred

- [x] DX-003 — `.parse/` DB path → user cache dir or `--index` flag
  - Category: DX · Effort: XS · Source: ISSUES B17
  - **Decision (2026-11-30):** keep `./.parse/index.db` default — per-project index matches `.pytest_cache`-style tooling conventions and avoids cross-project symbol leakage; `PARSE_INDEX_DB` env override covers custom locations. No code change needed; documented here as resolved-by-decision.

- [x] ARCH-002 — Wire `.scm` query corpus into Python engine (`Language.query`)
  - Category: Strategic · Effort: L · Dependencies: stable analyzer output
  - Done 2026-11-30: `src/query/scm.py` compiles every top-level pattern of `queries/<lang>_*.scm` individually via `tree_sitter.Query` (per-pattern resilience to grammar drift); evaluates custom predicates `#has-parent?`/`#not-has-parent?`/`#has-type?` (standard `#eq?`/`#match?`/etc. are auto-applied by the binding); `#set!` surfaced via `pattern_settings`; `#select-adjacent!`/`#lineage-from-name!` treated as pass-through metadata
  - CLI: `parse -o tags <file>` and `inspect -m tags <file>` (+ `--query-dir`, `$PARSE_QUERY_DIR`); `kernel.tags()`
  - Verified: `test_files/test.py` → 18 symbols + 3 call refs matching golden semantics (decorated defs deduped to outermost span, `__init__`→constructor, imports name module w/ named imports in captures); JS corpus parity confirmed (no class_declaration pattern exists in corpus — same as golden)
  - Tests: `tests/test_scm_tags.py` — 20 tests
  - Follow-ups: ~~lineage output~~ done (span-containment `lineage`/`lineage_types` fields, verified vs golden); corpus gaps (e.g. JS class_declaration) are upstream query work — adding patterns would break Go-binary golden parity; `queries/` wheel packaging resolved separately as DX-004
  - Multi-language smoke (2026-11-30): fixed `typescript`/`tsx` language resolution — `tree-sitter-typescript` exposes `language_typescript()`/`language_tsx()` (no `tree_sitter_tsx`/bare `language()`); added `_MODULE_ATTR` override in `src/core/languages.py`. Verified py/js/ts/tsx/go. Known limitation: several `typescript_*.scm` patterns fail to compile against tree-sitter-typescript 0.23.2 (corpus targets a different grammar version, e.g. expects `object_type` where grammar emits `interface_body`) — surfaced as per-pattern warnings; patching shared corpus deferred to avoid Go-binary golden drift.

- [x] DX-004 — Ship `queries/` corpus inside the Python wheel/sdist
  - Category: DX/Packaging · Effort: S · Source: ARCH-002 follow-up
  - Done 2026-11-30: corpus moved to `src/query/queries/` (canonical, inside package); root `queries/` kept as symlink so `-tags_query_dir queries` and all docs/scripts keep working; `[tool.setuptools.package-data]` + `MANIFEST.in` ship the 47 `.scm` files; `find_queries_dir` prefers the packaged copy. Verified: wheel contains all `.scm` files and `parse -o tags` works from a clean venv wheel install.

- [x] FEAT-004 — LSP server mode / SARIF output / versioned JSON schemas
  - Category: Advanced · Effort: L–XL · Gate: user validation → **implemented 2026-11-30**
  - Versioned schemas: `src/contracts/version.py` (`SCHEMA_VERSION = "1.0.0"`); `schema_version` emitted by `FileAnalysis.to_dict`, `QueryResult.to_dict`, and `tags_for_source` (incl. error paths); JSON Schema docs in `src/contracts/schemas/*.schema.json`, shipped via package-data + MANIFEST.in
  - SARIF: `src/output/sarif.py` — `tags_to_sarif()` emits SARIF 2.1.0; `parse -o sarif <file>` maps `error`→error result (`parse.error`) and each query warning→warning result (ruleId `<query-stem>#pattern-<n>`)
  - LSP: `parse lsp` — stdio JSON-RPC server (`src/lsp/server.py`): `initialize`/`shutdown`/`exit`, `didOpen`/`didChange`(full)/`didClose`/`didSave` → `publishDiagnostics` (tree-sitter ERROR + missing-node diagnostics, UTF-16 column conversion), `documentSymbol` → hierarchical `DocumentSymbol` from the `.scm` corpus (span-containment nesting, LSP SymbolKind mapping, non-outline kinds filtered)
  - Tests: `tests/test_feat004.py` — 11 tests; verified live over real stdio session
  - Deferred scope: hover/completion/definition, incremental sync, workspace-wide LSP features
