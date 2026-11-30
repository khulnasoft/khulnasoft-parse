# khulnasoft-parse — Audit Executive Summary

**Date:** 2026-11-30 · **Scope:** full repository (~2,200 LOC Python, 46 tree-sitter `.scm` queries, shell/CI tooling) · **Method:** static review + live execution of the Python CLI in a clean venv (Python 3.12, `tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`).

## What this project is

Two partially-overlapping products in one repo:

1. **Go binary distribution** (`parse`, fetched by `download_parse.sh` from GitHub releases) — a tree-sitter "tags" query engine covering ~20 languages, validated by golden files.
2. **Python "Semantic Code Intelligence Engine v2"** (`src/`) — pipeline (Parse → Normalize → Analyze → Graph) behind `SystemKernel`, with CLI commands `parse`, `inspect`, `ai`, `report`, `diff`, plus unused indexing/caching/watching infrastructure.

## Verdict

Experimental/research maturity. The Python path works for a narrow happy path but **returns incorrect results** (stale cache, empty AST output on cache hits), **crashes on Python < 3.10**, has **no packaging metadata**, and contains **substantial dead code**. Several README-advertised features (cross-file impact analysis, watch mode, `query` command) do not actually function.

## Top risks

| Risk | Severity | Status |
|---|---|---|
| Persistent SQLite cache serves stale analysis forever (no mtime check) | High | Confirmed by reproduction |
| `parse -o ast|normalized|sexp` prints empty output once a file is indexed | High | Confirmed by reproduction |
| Unverified binary download (no checksum/signature/platform detection) | Medium | Confirmed by inspection |
| No `pyproject.toml`/`requirements.txt`; Python ≥3.10 required but undeclared → `TypeError` crash on 3.9 | High | Confirmed |
| Graph is per-file only — cross-file calls/impact impossible despite README claims | High | Confirmed by construction |
| `diff` command depends on unverifiable Go-binary output format; likely broken | Medium | Likely (binary is Linux ELF, could not execute on macOS host) |

## Strongest aspects

- Clean layered intent: `contracts` → `core` → `semantic` → `graph` → `query` → `kernel` → `cli`.
- Sensible dataclass contracts in `src/contracts/types.py`.
- Real tree-sitter integration with a working pipeline.
- 1,911 lines of hand-tuned `.scm` tag queries — the repo's most valuable asset.
- Golden tests for the binary track.

## Biggest opportunities

- **Unify on the Python engine + the `.scm` corpus.** Python's `tree_sitter` API can execute the same tag queries natively, eliminating the external binary, its supply-chain risk, and the dual-implementation drift — the highest-leverage strategic move.
- **Make the graph cross-file-aware.** With the SQLite index fixed for freshness, resolving call targets against the workspace symbol table turns `impact`/`report --graph` from cosmetic into genuinely useful.
- **Position AI modes honestly.** Today they are dry-run prompt generators; either document that or bound payloads so live LLM calls are viable.

## Scores

| Dimension | Score |
|---|---|
| Overall | 4/10 |
| Architecture | 5/10 |
| Code quality | 5/10 |
| Security | 6/10 |
| Testing | 2/10 |
| Documentation | 5/10 |
| Developer experience | 3/10 |
| Feature completeness | 4/10 |
| Production readiness | 2/10 |

## Artifact index

- [ARCHITECTURE.md](ARCHITECTURE.md) — structure, design review, proposed direction
- [ISSUES.md](ISSUES.md) — confirmed bugs, risks, technical debt
- [GAP_ANALYSIS.md](GAP_ANALYSIS.md) — missing capabilities vs. stated goals
- [SUGGESTIONS.md](SUGGESTIONS.md) — prioritized recommendations (P0–P3)
- [ROADMAP.md](ROADMAP.md) — phased implementation plan
