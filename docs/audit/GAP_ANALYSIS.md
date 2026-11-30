# Feature Gap Analysis

> **Updated 2026-11-30 (post-implementation, commit `6f043af`).** Statuses re-verified against source.
> Legend: ✅ complete · 🟡 partial · 🔴 missing · ⚪ dead/unreachable · ❓ unverified.

## Inventory vs. README claims (current)

| Feature | Status | Evidence / remaining gap |
|---|---|---|
| AST parsing | ✅ | Python path works for any installed `tree-sitter-*` grammar; `src/core/languages.py` registry covers ~40 suffixes. ".scm" corpus now runs in Python too (`src/query/scm.py`) |
| Tree-sitter query engine (`.scm`) | ✅ | `parse -o tags` / `inspect -m tags` execute `queries/*.scm` natively; custom predicates handled; per-pattern compile resilience |
| Semantic understanding (tags, intents) | ✅ | Kind-tags bug fixed (`function`/`class`/`type` now assigned); 8 intents; heuristic keyword tagger |
| Dependency graph | ✅ | **Cross-file resolution implemented** in `build_from_reports`; same-file preference, ambiguous→all candidates |
| Graph traversal / impact | ✅ | `inspect --mode traverse` (per-file) and `--workspace` (indexed cross-file graph); `find_paths` capped at 100 |
| AI reasoning | 🟡 | OpenAI-only; dry-run without key; payload now capped at 200 items; docstring injection surface remains (low) |
| Intent-based search | ✅ | `inspect --mode query --query "intent:x"`; stage-2 `graph_edges` still computed-but-unused in `QueryResult` (B7 residual) |
| AST diff | ✅ | Rewritten on Python AST path (`difflib` child matching); no binary dependency |
| Repo memory / caching | ✅ | mtime+size+`ANALYSIS_SCHEMA_VERSION` freshness; self-migrating schema; `inspect --mode search` exposes `search_by_*` |
| Watch mode | ✅ | `parse watch <dir> [--interval]` wired to `FileWatcher` + freshness-checked analyze |
| `query` subcommand | 🔵 N/A | Intentional: query lives under `inspect --mode query` (README corrected) |
| GEXF export | 🔴 removed | Was unused + unescaped; deleted |
| Packaging | ✅ | `pyproject.toml`, `requires-python>=3.10`, per-language extras, `parse` console script |
| Unit tests | ✅ | `tests/test_kernel.py` — 15 pytest tests; ruff in CI |

## Remaining gaps

### Essential

| Gap ID | Capability | Current state | Why it matters | Proposed solution | Priority | Effort | Deps | Status |
|---|---|---|---|---|---|---|---|---|
| G-01 | `.scm` queries in Python engine | ✅ `src/query/scm.py` runs corpus via `tree_sitter.Query`; `parse -o tags` / `inspect -m tags`; custom predicates evaluated; golden-parity verified on py/js; corpus shipped in wheel (DX-004) | Lineage output (`#lineage-from-name!`) not yet emitted | `src/query/scm.py`; `--query-dir`/`PARSE_QUERY_DIR` | P1 | L | stable analyzer | ✅ DONE (ARCH-002) |
| G-02 | Release pipeline for binary assets | 🔴 | SEC-001 residual: platform assets + `parse.sha256` not published | Publish `parse-<os>-<arch>.gz` + checksums in releases | P2 | M | release infra access | OPEN |
| G-03 | Workspace graph freshness for traverse | ✅ `workspace_analyses` now freshness-checks every indexed file and re-analyzes stale/missing entries | Self-healing index on `inspect --mode traverse --workspace` | `kernel.workspace_analyses(refresh=True)` | P2 | S | BUG-001 done | ✅ DONE |

### High-value

| Gap | Why it matters | Solution | Priority |
|---|---|---|---|
| QueryEngine stage-2 graph edges unused (B7) | Advertised "intent → filters → graph traversal" doesn't return edges | Include matched edges in `QueryResult` | P2 |
| Iterative AST walkers (B9) | `RecursionError` risk on deep files | Convert `ts_node_to_astnode`/`node_to_dict`/`to_sexp` to iterative | P2 |
| Parallel `report` | Sequential parse+analyze doesn't scale | Process pool over `iter_source_files` | P2 |
| `.parse/` DB location (B17) | CWD side effect | `--index-db` flag or user cache dir default | P3 |
| Docstring→LLM prompt-injection hardening | File content sent verbatim to OpenAI | Delimiter-wrap + trust-boundary docs | P2 |
| Review-artifact docs at root | Doc noise | Move `CODE_REVIEW.md`, `REVIEW_COMPLETION_REPORT.md`, `IMPROVEMENTS_SUMMARY.txt`, `DOCUMENTATION_INDEX.md` into `docs/` | P3 |
| mypy / stricter typing | `src/` has no type checking in CI | `mypy` step; fix or baseline violations | P2 |

### Nice-to-have / speculative

- ~~LSP server mode, SARIF output, versioned JSON schemas~~ — **done (FEAT-004, 2026-11-30)**: `parse lsp`, `parse -o sarif`, `schema_version` + JSON Schemas.
- Real graph DB backend — only if cross-file graph proves valuable at scale.
- `.scm`-driven semantic tags in Python path (depends on G-01).

## Production-readiness gaps (updated)

| Area | State |
|---|---|
| Reliability | ✅ cache freshness + schema versioning; ✅ AST modes always fresh; ✅ report surfaces errors |
| Observability | ◐ no logging framework; `print` only; no `--verbose` |
| CI | ✅ single workflow: install + golden + pytest + ruff (binary golden tests still need Linux runner — fine, CI is ubuntu) |
| Supply chain | ◐ `download_parse.sh` verifies platform + optional checksum; **release pipeline must publish hashes** (G-02) |
| Docs | ✅ README corrected; audit docs under `docs/audit/`; root review artifacts remain (P3) |
