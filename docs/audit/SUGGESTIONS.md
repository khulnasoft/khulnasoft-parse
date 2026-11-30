# Prioritized Recommendations

Effort: XS <0.5d · S 0.5–1d · M 2–5d · L 1–2wk · XL >2wk.

## P0 — Critical (correctness & basic viability)

| ID | Recommendation | Problem solved | Benefit | Effort | Deps |
|---|---|---|---|---|---|
| R1 | **Fix cache freshness + context completeness.** Store `mtime`+`size` in `files` table; validate in `WorkspaceIndex.get()`; on cache hit either restore full context or bypass cache for AST-output commands. Add regression tests. | B2, B3 — stale/wrong results | CLI becomes truthful | S | — |
| R2 | **Add `pyproject.toml`** (`requires-python>=3.10`, deps `tree-sitter` + language extras + optional `openai`); make `pip install -e .` work. | B1, undeclared deps, no install path | Reproducible setup | XS | — |
| R3 | **Resolve `diff` command.** Verify real `./parse` stdout format; if unreliable, reimplement diff over Python `ASTNode`s; handle `OSError`. | B5 — likely-broken command | Removes ❓ feature | S | R2 |

## P1 — High (architecture, dead code, core gaps)

| ID | Recommendation | Problem solved | Benefit | Effort | Deps |
|---|---|---|---|---|---|
| R4 | **Decide the product strategy:** (a) Python engine absorbs `.scm` corpus via `Language.query` and binary becomes optional, or (b) Go binary is primary and `src/` slims to a wrapper. Document the decision. | Dual-implementation drift; unclear ownership | One source of truth | M (decision) + L (option a) | R2 |
| R5 | **Delete dead code:** `cli/commands/{parse,inspect,report,ai}.py`, `contracts/interfaces.py`, `to_gexf`, `match_intents`, `subgraph`, unused `search_by_*` — or wire them. Move `get_language`/`_make_parser` → `src/core/languages.py`; unify the 5 language-map copies. | ~500 LOC dead; layering inversion; drift | Smaller, honest surface | S | R2 |
| R6 | **Make graph cross-file-aware:** resolve call targets against `WorkspaceIndex` symbol table; qualify import edges to module/file nodes. | B4 — headline feature non-functional | Real impact analysis | M | R1 |
| R7 | **Fix `report`:** respect `.gitignore`/hidden dirs (`pathspec`), surface per-file errors in JSON, batch SQLite commits. | B6 | Trustworthy repo reports | S | R1 |
| R8 | **Harden `download_parse.sh`:** `uname` platform/arch detection + published SHA256 verification. | Supply-chain; macOS users get Linux ELF today | Safe installs | S | release process change |

## P2 — Medium (DX, testing, quality)

| ID | Recommendation | Problem solved | Benefit | Effort | Deps |
|---|---|---|---|---|---|
| R9 | **Wire or delete `src/watch/`:** add `watch` subcommand (file watcher + incremental re-analysis) or remove module and fix README. | README claims ✅; code unreachable | Honesty + possible feature | S | R1, R6 |
| R10 | **pytest suite for `src/`:** analyzer per-language fixtures, store round-trip, traversal on synthetic multi-file graph, cache invalidation, `parse -o ast` idempotence. Merge duplicate CI workflows; add `ruff` + `mypy`. | Testing score 2/10; bugs B1–B3 uncaught | Regression safety | M | R1, R2 |
| R11 | **Bound AI payloads:** truncate symbols/edges, delimiter-wrap file-derived content, drop arbitrary `symbols[0]` impact target or make it a flag. | B16 cost/injection | Viable live LLM calls | XS | — |
| R12 | **Expose index search:** `inspect --mode search` or restore a `query` subcommand using `search_by_tag`/`search_by_name`. | Implemented-but-dead capability | Uses existing code | XS | R5 |
| R13 | **Perf hygiene:** set-backed dedup in `CodeGraph`; iterative AST walkers (or recursion guard); LIKE-metachar escaping in store. | B9, B10, B12, B13 | Scaling headroom | S | — |

## P3 — Low (polish, optional)

| ID | Recommendation | Effort |
|---|---|---|
| R14 | Consolidate root review-artifact docs (`CODE_REVIEW.md`, `REVIEW_COMPLETION_REPORT.md`, `IMPROVEMENTS_SUMMARY.txt`, `DOCUMENTATION_INDEX.md`) into `docs/` or remove; update README inaccuracies (watch, `query` cmd, language count) | XS |
| R15 | Per-language visibility rules or `unknown` default (B11); unique node ids via `start_byte` (B8) | XS |
| R16 | Versioned JSON output schemas per command | S |
| R17 | LSP server mode / SARIF output — only if user research justifies | L–XL |

## Quick wins (each < half day, high value)

1. R2 — `pyproject.toml` (unblocks everything else).
2. Dead-code deletion pass (R5 partial): ~500 LOC gone, zero risk.
3. README corrections: remove `query`/`watch` claims or add commands.
4. `download_parse.sh` `uname` case block (even before checksum infra exists).
5. Minimal cache fix: `stat` file in `WorkspaceIndex.get`, compare stored mtime.
6. `.parse/` DB path → user cache dir or `--index` flag.
