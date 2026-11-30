# Implementation Roadmap

> **Progress (2026-11-30):** Phase 1 ✅ complete · Phase 2 ✅ complete · Phase 3 ✅ substantially complete (cross-file graph, report fixes, watch mode, search) · Phase 4 ◐ partial (dedup/path-cap/LIKE done; recursion + parallel report deferred) · Phase 5 ✅ complete (pytest + ruff + **mypy clean & CI-enforced**) · Phase 6 ✅ core decision executed — **R4 resolved as Python-unified**: `src/query/scm.py` runs the `queries/*.scm` corpus via `tree_sitter.Query` (`parse -o tags`, `inspect -m tags`); remaining Phase 6 items: lineage output, LSP/SARIF (FEAT-004 gated); wheel packaging done (DX-004)

Dependency-aware sequencing. Each phase has objectives, tasks, and completion criteria. Adjust scope to the R4 strategy decision (Python-unified vs binary-primary).

---

## Phase 1 — Critical Fixes & Stability (P0) — ✅ COMPLETE

**Objective:** The CLI must produce correct, fresh, installable output.

| Task | Recommendation | Effort |
|---|---|---|
| 1.1 | Add `pyproject.toml`: `requires-python>=3.10`, `tree-sitter` dep, language extras, optional `openai`; verify `pip install -e .` | XS (R2) |
| 1.2 | Cache freshness: `mtime`+`size` columns in `files` table; validate in `WorkspaceIndex.get()`; bypass cache when `parse_result`/`normalized_nodes` required (fixes B2, B3) | S (R1) |
| 1.3 | Regression tests: `parse -o ast` twice → identical; edit file → re-parse reflects change | XS (part of R10) |
| 1.4 | Resolve `diff`: verify `./parse` stdout contract; fallback to Python AST diff; handle `OSError` | S (R3) |

**Dependencies:** none. **Outcome:** truthful CLI on any supported Python. **Done when:** B1–B3, B5 closed or explicitly descoped; `pip install -e . && parse …` works on a fresh machine.

---

## Phase 2 — Architecture & Technical Debt (P1) — ✅ COMPLETE

**Objective:** One honest code path; no dead weight; safe installs.

| Task | Recommendation | Effort |
|---|---|---|
| 2.1 | **R4 decision:** Python-unified (absorb `.scm` via `Language.query`) vs binary-primary. Write ADR. | M |
| 2.2 | Delete dead code: `cli/commands/{parse,inspect,report,ai}.py`, `contracts/interfaces.py`, `to_gexf`, `match_intents`, `subgraph`, unused `search_by_*`; consolidate command layer to `main.py` handlers | XS–S (R5) |
| 2.3 | Move `get_language`/`_make_parser` → `src/core/languages.py`; single extension→module registry covering `.scm` languages; replace 5 drifting copies | S (R5) |
| 2.4 | Add `library: Optional[str]` to `AnalysisContext`; remove `__dict__` smuggle | XS |
| 2.5 | Harden `download_parse.sh`: platform/arch detection + SHA256 (requires publishing hashes in releases) | S (R8) |
| 2.6 | Consolidate duplicate CI workflows into one; `actions/checkout` current version | XS |

**Dependencies:** Phase 1 (R2 enables packaging; R1 informs cache design). **Done when:** `src/` has no unreachable modules; one language registry; README matches `main.py` subcommands.

---

## Phase 3 — Core Feature Gaps (P1) — ✅ COMPLETE

**Objective:** Deliver the advertised product: cross-file graph, trustworthy reports, optional watch.

| Task | Recommendation | Effort |
|---|---|---|
| 3.1 | Cross-file graph: resolve call targets against `WorkspaceIndex` symbol index; import edges → module/file nodes; unique node ids incl. `start_byte` | M (R6, fixes B4, B8) |
| 3.2 | `report`: `.gitignore`-aware scanning (`pathspec`), per-file error list, batch commits | S (R7) |
| 3.3 | Watch decision: add `watch`/`serve` subcommand using `src/watch/` + incremental re-analysis, **or** delete module and correct README | S (R9) |
| 3.4 | ~~If R4=Python-unified: `src/core/queries.py` running `queries/*.scm` via `Language.query`; port golden tests~~ → **done as `src/query/scm.py`** (`parse -o tags` / `inspect -m tags`) | M–L ✅ |
| 3.5 | Expose index search (`inspect --mode search`) using existing `search_by_*` | XS (R12) |

**Dependencies:** Phase 2 (clean structure), Phase 1 (fresh index). **Done when:** `inspect --mode traverse --traverse impact` shows cross-file dependents after multi-file indexing; `report` on a repo returns errors, not silence.

---

## Phase 4 — Performance & Scalability (P2) — ◐ PARTIAL

**Objective:** Remove scaling ceilings before they bind.

| Task | Effort |
|---|---|
| 4.1 | Set-backed dedup in `CodeGraph` (B13); benchmark `report` on a mid-size repo first | S (R13) |
| 4.2 | Iterative AST walkers or recursion guard + depth tests (B9) | S |
| 4.3 | Bound AI payloads: truncate symbols/edges, delimiter-wrap file content (B16) | XS (R11) |
| 4.4 | Parallel `report` (process pool) — only if 4.1 profiling shows need | M |
| 4.5 | `find_paths` result cap / BFS shortest-path variant (B12) | XS |

**Dependencies:** Phase 3 (graph shape affects perf characteristics). **Done when:** `report` on a ~1k-file repo completes in reasonable time with profiling notes.

---

## Phase 5 — Developer Experience & Quality (P2) — ◐ PARTIAL

**Objective:** Make the repo maintainable by contributors other than the author.

| Task | Effort |
|---|---|
| 5.1 | pytest suite for `src/`: per-language analyzer fixtures, store round-trip, traversal on synthetic graphs, cache invalidation, idempotent `parse -o ast` | M (R10) |
| 5.2 | `ruff` lint + `mypy` in CI; fix or baseline existing violations | S |
| 5.3 | Docs: consolidate root review artifacts into `docs/`; rewrite README quick-start against real commands; add CONTRIBUTING verification steps | S (R14) |
| 5.4 | LIKE-metachar escaping / normalized tag table (B10); visibility heuristic fix or `unknown` (B11) | XS (R15) |

**Dependencies:** Phase 1–2. **Done when:** CI runs `src/` tests; a new contributor can install, test, and lint in <15 min.

---

## Phase 6 — Advanced Features & Competitive Advantages (P3, optional) — ◐ MOSTLY DONE

**Implemented 2026-11-30 (FEAT-004):**

| Candidate | Status |
|---|---|
| LSP server mode | ✅ `parse lsp` — stdio JSON-RPC; `documentSymbol` (hierarchical, `.scm`-driven) + `publishDiagnostics` (tree-sitter error/missing nodes). Deferred: hover/completion/definition, incremental sync |
| SARIF output | ✅ `parse -o sarif` — SARIF 2.1.0 from tags error/warnings (`src/output/sarif.py`) |
| Versioned JSON output schemas | ✅ `SCHEMA_VERSION` on all JSON outputs + `src/contracts/schemas/*.schema.json` shipped in wheel |
| Real graph DB backend | ⬜ only if cross-file graph proves valuable at scale |

---

## Cross-cutting notes

- **R4 is the pivotal decision.** Option (a) — Python engine + `.scm` corpus — removes the binary supply-chain problem and unifies testing; option (b) keeps two implementations forever. Recommend (a) unless the Go binary has capabilities the `.scm`+Python path demonstrably lacks.
- Every phase is incremental; no rewrite required. Phase 1 alone removes the "wrong answers" failure mode.
- Do **not** add features (LSP, graph DB, AI modes expansion) before Phase 3 proves the core graph value.
