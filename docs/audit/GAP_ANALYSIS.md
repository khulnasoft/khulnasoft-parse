# Feature Gap Analysis

Statuses verified against source code, not documentation. Legend: ✅ complete · 🟡 partial · 🔴 missing · ⚪ dead/unreachable · ❓ unverified.

## Inventory vs. README claims

| Feature | README claim | Verified status | Evidence / gap |
|---|---|---|---|
| AST parsing | ✅ "30+ languages" | 🟡 | Python path only works for languages with installed `tree_sitter_*` packages (CI installs 3); ad-hoc suffix map covers js/ts/py/rb only; `.scm` corpus covers ~20 langs but is only usable via Go binary |
| Tree-sitter query engine | ✅ unified | 🟡 | `.scm` queries run only in Go binary; Python `tree_sitter` `Language.query` API unused |
| Semantic understanding (tags, intents) | ✅ | 🟡 | `semantic/` works; heuristic keyword tagger; only 8 intents in `intent_map.py` |
| Dependency graph | ✅ | 🟡 | Per-file only — cross-file edges impossible (B4) |
| Graph traversal / impact | ✅ | 🟡 | Algorithms exist; meaningful only intra-file; `find_paths` exponential; `subgraph` dead |
| AI reasoning | ✅ | 🟡 | OpenAI-only, dry-run without key; unbounded payload; docstring injection surface |
| Intent-based search | ✅ `--intent` | 🟡 | No `--intent` flag — it's `inspect --mode query --query "intent:x"`; stage-2 graph traversal dead (B7) |
| AST diff | ✅ | ❓ | `commands/diff.py` depends on unverifiable binary output format (B5) |
| Repo memory / caching | ✅ SQLite index | 🟡 | Works but **stale forever** (B2); `search_by_*` unreachable from CLI |
| Watch / incremental | ✅ file watcher | ⚪ | `watch/` exists but **no CLI command**; `analyze_incremental` uncalled |
| `query` subcommand | shown in diagram | 🔴 | Does not exist; only `inspect --mode query` |
| GEXF export | — | ⚪ | Implemented, unused, unescaped |
| LSP / serve mode | — | 🔴 | Nothing; natural fit for this architecture |
| SARIF / stable JSON schema | — | 🔴 | Outputs are ad-hoc dicts; no versioning |
| Parallel `report` | — | 🔴 | Sequential per-file parse+analyze+commit |

## Essential missing capabilities

1. **Cross-file analysis.** The stated purpose ("Dependency Graph", "impact analysis", "Repo memory") requires resolving symbols across files. `report` produces a graph that cannot contain one cross-file call. *Why it matters:* it's the product's headline differentiator. *Solution:* resolve call targets against `WorkspaceIndex` symbol table; qualify import edges to module/file nodes. *Priority: P0 for stated goals.*
2. **Index freshness.** Cache/DB must validate mtime/size before serving. *Priority: P0 — currently returns wrong answers.*
3. **Packaging.** `pyproject.toml` with `requires-python>=3.10`, core deps, per-language extras, optional `openai`. *Priority: P0.*
4. **Working `diff`.** Either verify the Go binary's output contract or reimplement on the Python AST path. *Priority: P0.*
5. **A `watch`/`serve` command or deletion of `src/watch/`.** README claims ✅; code is unreachable. *Priority: P1.*

## High-value improvements

| Gap | Why it matters | Proposed solution | Priority |
|---|---|---|---|
| Single language registry | 5+ drifting copies; blocks "30+ languages" claim | `src/core/languages.py`: ext → module map covering the `.scm` corpus | P1 |
| `.scm` queries usable from Python | Eliminates Go-binary dependency, its supply-chain risk, and dual-implementation drift | `Language.query()` over `queries/*.scm`; reuse golden tests | P1 (strategic) |
| Error surfacing in `report` | Silent `except: pass` hides all failures | Return per-file error list in JSON | P1 |
| `.gitignore`-aware scanning | `rglob` walks `.git`, `node_modules`, dotdirs | `pathspec`-based filtering | P1 |
| Test suite for `src/` | Zero unit tests; two confirmed bugs slipped through | pytest: analyzer fixtures, store round-trip, traversal, cache invalidation | P1 |
| Bounded AI payloads | Token/cost blowup; injection surface | Truncate/summarize; delimiter-wrap file-derived content | P2 |
| Index search CLI | `search_by_tag`/`search_by_name` implemented but unreachable | Expose via `inspect --mode search` or `query` subcommand | P2 |
| Stable output schemas | Consumers can't rely on ad-hoc dicts | Versioned JSON schema per command | P2 |

## Nice-to-have / speculative

- LSP server mode (`inspect`/`query` as LSP extensions) — natural fit, larger effort.
- SARIF output for AI `review` mode — interoperability with security tooling.
- Parallel `report` via process pool — only after profiling.
- Graph export to real graph DB (Neo4j/SQLite graph tables) — only if graph features prove useful.
- Query result streaming for huge files.

## Production-readiness gaps

| Area | Gap |
|---|---|
| Reliability | Stale cache (B2), empty AST output (B3), silent report errors (B6) |
| Observability | No logging framework; `print` to stderr; no `--verbose`/`--quiet` |
| CI | Two overlapping workflows; `src/` never tested; `actions/checkout@v3` outdated |
| Supply chain | Unverified binary download; undeclared Python deps |
| Docs | README partially inaccurate (watch, query cmd, language count) |
