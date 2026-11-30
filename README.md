# khulnasoft-parse

**Semantic Code Intelligence Engine** — AST parsing, semantic analysis, cross-file dependency graphs, intent-based queries, SARIF/LSP integration, and optional AI-assisted review across 30+ languages via tree-sitter.

[![CI](https://github.com/khulnasoft/khulnasoft-parse/actions/workflows/parse-ci.yml/badge.svg)](https://github.com/khulnasoft/khulnasoft-parse/actions/workflows/parse-ci.yml)
[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        CLI Layer                                 │
│   parse │ inspect │ ai │ report │ diff │ watch │ lsp              │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│                    System Kernel                                 │
│               Pipeline: Parse → Normalize → Analyze → Graph      │
└───────────────────────────┬──────────────────────────────────────┘
                            │
              ┌─────────────┼─────────────┬────────────────┐
              ▼             ▼             ▼                ▼
┌─────────────────────┐ ┌─────────┐ ┌──────────┐ ┌──────────────┐
│  AST Engine         │ │ Semantic│ │ Graph    │ │ AI Engine    │
│  (tree-sitter)      │ │ Layer   │ │ Engine   │ │ explain      │
│  30+ languages      │ │ tags    │ │ traversal│ │ review       │
│                     │ │ intent  │ │ impact   │ │ design       │
└─────────────────────┘ └─────────┘ └──────────┘ └──────────────┘
                            │             │
                            └──────┬──────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                    Index / Memory Layer                          │
│              SQLite Store │ Cache │ Workspace │ File Watcher      │
└──────────────────────────────────────────────────────────────────┘
```

Two interchangeable front-ends share the same `.scm` query corpus:

- **Python engine** (`src/`, this package) — pip/uv-installable, cross-platform
- **Go binary** (`./parse`, optional) — downloaded via `scripts/download_parse.sh`, used for golden-test parity

---

## Features

| Capability | Go binary | Python engine |
|---|---|---|
| AST parsing | ✅ 30+ languages | ✅ any installed `tree-sitter-*` grammar |
| `.scm` tag queries | ✅ | ✅ `parse -o tags` / `inspect -m tags` run the corpus natively |
| Semantic understanding | ❌ | ✅ tags + intents |
| Dependency graph | ❌ | ✅ cross-file traversal + impact analysis |
| AI reasoning | ❌ | ✅ explain / review / design (dry-run without API key) |
| Intent-based search | ❌ | ✅ `inspect --mode query --query "intent:auth"` |
| AST diff | ❌ | ✅ `diff old.py new.py` |
| Repo memory / caching | ❌ | ✅ SQLite index (mtime + schema-version freshness) |
| Watch mode | ❌ | ✅ `parse watch <dir>` |
| SARIF output | ❌ | ✅ `parse -o sarif` (SARIF 2.1.0) |
| LSP server | ❌ | ✅ `parse lsp` (documentSymbol + diagnostics) |
| Versioned JSON | ❌ | ✅ `schema_version` on all outputs + JSON Schemas |

---

## Quick Start

Requires [uv](https://docs.astral.sh/uv/) (`.python-version` pins 3.12).

```bash
# 1. Install with the grammars you need
uv sync --extra python --extra javascript   # add more --extra <lang> as needed

# 2. Parse a file — AST output
uv run parse parse tests/test_files/test.py -o ast

# 3. Semantic analysis (symbols, tags, complexity)
uv run parse parse tests/test_files/test.py -o semantic

# 4. .scm tag queries (same corpus as the Go binary, incl. lineage)
uv run parse parse tests/test_files/test.py -o tags

# 5. SARIF diagnostics for CI/security tooling
uv run parse parse tests/test_files/test.ts -o sarif

# 6. AI-powered code review (dry run without AI_API_KEY)
uv run parse ai tests/test_files/test.py --mode review

# 7. Dependency graph + cross-file impact analysis
uv run parse inspect tests/test_files/test.py --mode graph
uv run parse report tests/test_files
uv run parse inspect --mode traverse --workspace -t impact -s <symbol>

# 8. Intent- and tag-based queries
uv run parse inspect tests/test_files/test.py --mode query --query "intent:database"
uv run parse inspect --mode search --query "tag:authentication"

# 9. Watch a directory for changes
uv run parse watch tests/test_files

# 10. AST diff between two files
uv run parse diff old.py new.py
```

> **Note:** `uv run parse` invokes the `parse` console script, whose first
> argument is itself a subcommand (`parse`, `inspect`, …). The optional Go
> binary uses different syntax: `./parse -file …` (see below).

### Optional: native Go binary

```bash
./scripts/download_parse.sh
./parse -file tests/test_files/test.py -use_tags_query -tags_query_dir queries
```

The Go binary is what the golden tests (`scripts/test.sh`) validate against;
the Python engine is verified for parity on the same corpus.

---

## CLI Commands

```text
parse   <file>          Parse → ast / normalized / semantic / sexp / tags / sarif
inspect [file]          ast / semantic / graph / query / traverse / search / tags
                        (--workspace traverses the cross-file index graph)
ai      <file>          explain / review / design (LLM or dry-run)
report  <dir>           Architecture report + cross-file dependency graph
diff    <old> <new>     AST-level diff with added / removed / modified nodes
watch   <dir>           Re-analyze files as they change
lsp                    Language server over stdio (documentSymbol + diagnostics)
```

### Editor integration (LSP)

`parse lsp` speaks LSP over stdio — point your editor at it, e.g.:

```json
{
  "languageServers": {
    "parse": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/khulnasoft-parse", "parse", "lsp"]
    }
  }
}
```

Provides `textDocument/documentSymbol` (hierarchical outline from the `.scm`
corpus) and `publishDiagnostics` (syntax errors via tree-sitter).

### SARIF output

```bash
uv run parse parse file.ts -o sarif > results.sarif
```

Emits SARIF 2.1.0 — upload to GitHub code scanning or any SARIF consumer.
Parse errors map to `error`-level results; `.scm` query-pattern warnings
(grammar drift, impossible patterns) map to `warning`-level results.

### JSON output schemas

All JSON outputs carry `"schema_version": "1.0.0"`. JSON Schema documents
live in `src/contracts/schemas/` and ship inside the wheel.

---

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `PARSE_INDEX_DB` | `./.parse/index.db` | SQLite index location |
| `PARSE_QUERY_DIR` | auto-detected | Override `.scm` queries directory |
| `AI_API_KEY` | unset | Enable live LLM calls for `ai` modes (dry-run otherwise) |

---

## Modules

| Module | Path | Purpose |
|---|---|---|
| **Core** | `src/core/` | Language registry, tree-sitter wrapper, AST normalization |
| **Semantic** | `src/semantic/` | Tags, intent inference, code analysis |
| **Graph** | `src/graph/` | Builder, cross-file traversal, impact analysis, export (JSON/D3) |
| **Query** | `src/query/` | Intent engine + `.scm` tag-query runner (`scm.py`) + corpus (`queries/`) |
| **Index** | `src/index/` | SQLite store (mtime + schema-version freshness), cache, workspace |
| **AI** | `src/ai/` | LLM wrapper, prompts, graph-native explain/review/design |
| **Watch** | `src/watch/` | File watcher + incremental parser |
| **Contracts** | `src/contracts/` | Data types, `SCHEMA_VERSION`, JSON Schemas |
| **Kernel** | `src/kernel/` | Orchestrator, context, pipeline |
| **Output** | `src/output/` | SARIF emitter |
| **LSP** | `src/lsp/` | Language server (stdio JSON-RPC) |
| **CLI** | `src/cli/` | Entrypoint — all commands above |

---

## Query Support

Queries follow [tree-sitter code navigation conventions](https://tree-sitter.github.io/tree-sitter/code-navigation-systems).
Most captures include `@doc`. `@definition.*` also captures `@khulnasoft.parameters`.

| Capture | Python | TS | JS | Go | Java | C++ | PHP | Ruby | C# | Perl | Kotlin | Dart | Bash | C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `@definition.class` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| `@definition.function` | ✓ | ✓ | ✓ | ✓ | N/A | ✓ | ✓ | N/A | N/A | ✓ | ✓ | ✓ | ✓ | ✓ |
| `@definition.method` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `@definition.import` | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | N/A | ✓ | ✗ | ✓ | ✓ | ✗ | N/A | ✓ |
| `@reference.call` | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

<sub>Full table with all 16 captures → see [docs/QUERY_PATTERNS.md](docs/QUERY_PATTERNS.md)</sub>

### Query predicates

```text
#eq? / #not-eq?         Value equality check
#has-parent?            Parent node type check
#match? / #not-match?   Regex match
#select-adjacent!       Select contiguous nodes
#set!                   Metadata side-effect
#strip!                 Regex text removal
```

---

## Supported Languages

The **`.scm` corpus** (`src/query/queries/`, 47 files) covers:

```
python  javascript  typescript  tsx  jsx  go  java  c  cpp  csharp
kotlin  php  swift  bash  dart  ruby  perl  protobuf  html  vue
markdown  injections
```

The **Python engine** supports any language with an installed `tree-sitter-*`
grammar package — install per-language extras (e.g. `uv sync --extra go --extra rust --extra java`)
or pass `--library` with a compiled grammar `.so`. See `src/core/languages.py`
for the extension map.

> Note: query coverage varies per language — languages without corpus files
> return a clean "no .scm queries" error rather than failing.

---

## Development

```bash
uv sync --all-extras                    # everything: dev tools + all grammars
uv run pytest tests/ -q --ignore=tests/parse_test.py   # unit tests
./scripts/test-cov.sh                    # coverage (--html, --fail-under=N)
./scripts/format.sh                      # ruff format + lint --fix
uv run pre-commit install                # git hooks (ruff+mypy commit, pytest push)
./scripts/test.sh                        # golden tests (needs ./scripts/download_parse.sh)
uv run python tests/parse_test.py --mode all
```

CI runs pytest + mypy + ruff on every push/PR (`.github/workflows/parse-ci.yml`).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for query-authoring guidelines, and
[docs/](docs/) for the full documentation set (patterns reference, adoption
guide, quick reference).

---

<p align="center">
  <sub>Built with ❤️ by <a href="https://khulnasoft.com">KhulnaSoft</a> &amp; contributors ·
  <a href="https://github.com/khulnasoft/khulnasoft-parse/issues">Report issue</a> ·
  <a href="https://khulnasoft.canny.io/feature-requests/">Request feature</a></sub>
</p>
