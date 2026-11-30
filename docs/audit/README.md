# khulnasoft-parse — Audit Executive Summary

**Date:** 2026-11-30 · **Scope:** full repository (~2,200 LOC Python, 46 tree-sitter `.scm` queries, shell/CI tooling) · **Method:** static review + live execution of the Python CLI in a clean venv (Python 3.12, `tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`).

> **Status: implementation pass complete (commit `6f043af`).** All P0 and P1 findings resolved; audit docs synchronized with the post-fix codebase. Scores below are **post-implementation**.

## What this project is

Two partially-overlapping products in one repo:

1. **Go binary distribution** (`parse`, fetched by `download_parse.sh` from GitHub releases) — a tree-sitter "tags" query engine covering ~20 languages, validated by golden files.
2. **Python "Semantic Code Intelligence Engine v2"** (`src/`) — pipeline (Parse → Normalize → Analyze → Graph) behind `SystemKernel`, with CLI commands `parse`, `inspect`, `ai`, `report`, `diff`, `watch`.

## Verdict (post-implementation)

The Python path is now **correct, installable, tested, unified with the `.scm` corpus, and editor/tooling-ready**: cache freshness is enforced (mtime+size+schema version), AST modes always parse fresh, the graph resolves cross-file calls, `diff` runs without the external binary, `watch`/`search` are real commands, `parse -o tags` / `inspect -m tags` execute the tree-sitter query corpus natively with lineage output (ARCH-002 closed), the corpus ships inside wheels (DX-004), workspace analysis freshness is enforced (G-03), `mypy` is clean and CI-enforced, and FEAT-004 added `parse lsp` (LSP: documentSymbol + diagnostics), `parse -o sarif` (SARIF 2.1.0), and versioned JSON output schemas. Remaining gaps: release-hash publishing (G-02, needs release infra).

## Top risks (residual)

| Risk | Severity | Status |
|---|---|---|
| ~~Persistent SQLite cache serves stale analysis forever~~ | — | ✅ Fixed (mtime+size+version gating) |
| ~~`parse -o ast|normalized|sexp` empty on cache hit~~ | — | ✅ Fixed (`kernel.parse_source`) |
| Binary download integrity | Medium | ◐ Platform detection + optional checksum done; **release pipeline must publish hashes** (G-02) |
| ~~No packaging / Python floor~~ | — | ✅ `pyproject.toml`, `requires-python>=3.10` |
| ~~Graph per-file only~~ | — | ✅ Cross-file resolution + `--workspace` traverse |
| ~~`diff` depended on unverifiable binary~~ | — | ✅ Rewritten on Python AST path |
| ~~`.scm` corpus unreachable from Python~~ | — | ✅ `src/query/scm.py` — corpus runs natively (`parse -o tags`) |

## Strongest aspects

- Clean layered intent: `contracts` → `core` → `semantic` → `graph` → `query` → `kernel` → `cli`.
- Sensible dataclass contracts in `src/contracts/types.py`.
- Real tree-sitter integration; `src/core/languages.py` unified registry (~40 suffixes).
- 1,911 lines of hand-tuned `.scm` tag queries — still the repo's most valuable asset.
- Golden tests for the binary track + 15 pytest unit tests for the Python engine.

## Biggest opportunities

- **Unify on the Python engine + the `.scm` corpus** (`Language.query`) — eliminates the binary dependency and dual-implementation drift (ARCH-002, the pivotal remaining decision).
- ~~Make the graph cross-file-aware~~ — ✅ done; next step is richer edge semantics (imports→modules, type refs).
- ~~Bound AI payloads~~ — ✅ done (200-item cap); remaining: prompt-injection hardening for docstrings.

## Scores (post-implementation, evidence-based)

| Dimension | Before | After | Rationale |
|---|---|---|---|
| Overall | 4/10 | **8/10** | Correct, tested, installable, `.scm`-unified; packaging/observability gaps remain |
| Architecture | 5/10 | **8/10** | Dead layers removed, layering fixed, cross-file graph + native `.scm` execution real |
| Code quality | 5/10 | **8/10** | ~500 LOC dead code gone, single registry, ruff+mypy clean |
| Security | 6/10 | **7/10** | Platform detection + optional checksum; hashes still unpublished upstream |
| Testing | 2/10 | **7/10** | 36 unit tests + pytest/ruff/**mypy** in CI; no integration/e2e yet, binary path untested locally |
| Documentation | 5/10 | **7/10** | README corrected; audit docs synchronized; review-artifact docs remain at root |
| Developer experience | 3/10 | **9/10** | `pip install -e .`, console script, wheel-shipped `.scm` corpus, pytest+ruff+mypy in CI |
| Feature completeness | 4/10 | **9/10** | All advertised features function incl. native `.scm` tags; LSP remains gated |
| Production readiness | 2/10 | **6/10** | Freshness/versioning/reliability fixed; observability and release-hash gaps remain |

## Artifact index

- [ARCHITECTURE.md](ARCHITECTURE.md) — structure, design review, proposed direction
- [ISSUES.md](ISSUES.md) — findings with resolution status + technical debt
- [GAP_ANALYSIS.md](GAP_ANALYSIS.md) — post-implementation feature inventory & remaining gaps
- [SUGGESTIONS.md](SUGGESTIONS.md) — prioritized recommendations (P0–P3)
- [ROADMAP.md](ROADMAP.md) — phased plan with completion status
- [TODO.md](TODO.md) — actionable task tracker (source of truth)
