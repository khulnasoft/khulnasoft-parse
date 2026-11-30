# 🔬 khulnasoft-parse

<p>
  <b>🧬 Multi‑layer Static + Semantic + Graph + AI Code Intelligence Engine</b>
</p>

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        🖥️  CLI Layer                            │
│   parse │ inspect │ query │ ai │ report │ diff │ watch │ lsp    │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│                    🧠  System Kernel                             │
│               Pipeline: Parse → Normalize → Analyze → Graph      │
└───────────────────────────┬──────────────────────────────────────┘
                            │
              ┌─────────────┼─────────────┬────────────────┐
              ▼             ▼             ▼                ▼
┌─────────────────────┐ ┌─────────┐ ┌──────────┐ ┌──────────────┐
│  📐  AST Engine     │ │ 🧬      │ │ 🌐       │ │ 🤖           │
│  (tree-sitter)      │ │ Semantic│ │ Graph    │ │ AI Engine    │
│  30+ languages      │ │ Layer   │ │ Engine   │ │ explain      │
│                     │ │ tags    │ │ traversal│ │ review       │
│                     │ │ intent  │ │ impact   │ │ design       │
└─────────────────────┘ └─────────┘ └──────────┘ └──────────────┘
                            │             │
                            └──────┬──────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                    💾  Index / Memory Layer                      │
│              SQLite Store │ LRU Cache │ Workspace Manager        │
│              File Watcher │ Incremental Parser                   │
└──────────────────────────────────────────────────────────────────┘
```

---

## ✨ Features

| Capability | v1 (Go binary) | v2 (Python engine) |
|---|---|---|
| AST parsing | ✅ 30+ languages | ✅ languages with installed `tree-sitter-*` packages |
| Tree‑sitter query engine | ✅ `.scm` queries | ✅ `parse -o tags` / `inspect -m tags` run `queries/*.scm` natively |
| **Semantic understanding** | ❌ | ✅ tags + intents |
| **Dependency graph** | ❌ | ✅ cross-file traversal + impact analysis |
| **AI reasoning** | ❌ | ✅ explain / review / design (dry-run without API key) |
| **Intent‑based search** | ❌ | ✅ `inspect --mode query --query "intent:auth"` |
| **AST diff** | ❌ | ✅ `parse diff old.py new.py` (Python AST path) |
| **Repo memory / caching** | ❌ | ✅ SQLite index (mtime+schema-version freshness) |
| **Watch mode** | ❌ | ✅ `parse watch <dir>` |
| **SARIF output** | ❌ | ✅ `parse -o sarif <file>` (SARIF 2.1.0) |
| **LSP server** | ❌ | ✅ `parse lsp` (documentSymbol + diagnostics) |
| **Versioned JSON** | ❌ | ✅ `schema_version` on all JSON outputs + JSON Schemas |

---

## ⚡ Quick Start

```bash
# 1. Install the Python engine (Python >= 3.10, via uv — .python-version pins 3.12)
uv sync --extra python --extra javascript   # add more language extras as needed

# 2. Parse a file — see AST
uv run python -m src.cli.main parse tests/test_files/test.py -o ast

# 3. Semantic analysis (symbols, tags, complexity)
uv run python -m src.cli.main parse tests/test_files/test.py -o semantic

# 3b. .scm tag queries (same corpus as the Go binary)
uv run python -m src.cli.main parse tests/test_files/test.py -o tags

# 4. AI-powered code review (dry run without AI_API_KEY)
uv run python -m src.cli.main ai tests/test_files/test.py --mode review

# 5. Per-file dependency graph
uv run python -m src.cli.main inspect tests/test_files/test.py --mode graph

# 6. Index a repo, then run cross-file impact analysis
uv run python -m src.cli.main report tests/test_files
uv run python -m src.cli.main inspect --mode traverse --workspace -t impact -s <symbol>

# 7. Intent- and tag-based queries
uv run python -m src.cli.main inspect tests/test_files/test.py --mode query --query "intent:database"
uv run python -m src.cli.main inspect --mode search --query "tag:authentication"

# 8. Watch a directory for changes
uv run python -m src.cli.main watch tests/test_files

# 9. AST diff between two files
uv run python -m src.cli.main diff old.py new.py

# 10. (Optional) native Go binary for .scm tag queries
./scripts/download_parse.sh && ./parse -file tests/test_files/test.py -use_tags_query -tags_query_dir queries
```

---

## 🧬 v2 Modules

| Module | Path | Purpose |
|---|---|---|
| **Core** | `src/core/` | Tree‑sitter wrapper, AST normalization |
| **Semantic** | `src/semantic/` | Tags, intent inference, code analysis |
| **Graph** | `src/graph/` | Builder, cross-file traversal, impact analysis, export (JSON/D3) |
| **Query** | `src/query/` | Intent → semantic filters engine + `.scm` tag-query runner (`scm.py`) |
| **Index** | `src/index/` | SQLite store (mtime + schema-version freshness), cache, workspace |
| **AI** | `src/ai/` | LLM wrapper, prompts, graph‑native explain/review/design |
| **Watch** | `src/watch/` | File watcher used by `parse watch` |
| **Contracts** | `src/contracts/` | Unified data types (system contract) |
| **Kernel** | `src/kernel/` | Orchestrator, context, pipeline (the "brain") |
| **CLI** | `src/cli/` | Entrypoint — `parse`, `inspect`, `ai`, `report`, `diff`, `watch` |

---

## 📋 CLI Commands

```text
parse   <file>          Parse → ast / normalized / semantic / sexp / tags / sarif output
inspect [file]          AST / semantic / graph / query / traverse / search / tags modes
                        (--workspace traverses the cross-file index graph)
ai      <file>          AI explanation, code review, or design reconstruction
report  <dir>           Architecture report + cross-file dependency graph
watch   <dir>           Re-analyze files as they change
diff    <old> <new>     AST‑level diff with added / removed / modified nodes
lsp                  Language server over stdio (documentSymbol + diagnostics)
```

---

## 🔍 Query Support

Queries follow [tree‑sitter code navigation conventions](https://tree-sitter.github.io/tree-sitter/code-navigation-systems).  
Most captures include `@doc`. `@definition.*` also captures `@khulnasoft.parameters`.

| Capture | Python | TS | JS | Go | Java | C++ | PHP | Ruby | C# | Perl | Kotlin | Dart | Bash | C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `@definition.class` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| `@definition.function` | ✓ | ✓ | ✓ | ✓ | N/A | ✓ | ✓ | N/A | N/A | ✓ | ✓ | ✓ | ✓ | ✓ |
| `@definition.method` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `@definition.import` | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | N/A | ✓ | ✗ | ✓ | ✓ | ✗ | N/A | ✓ |
| `@reference.call` | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

<sup>Full table with all 16 captures → see [QUERY_PATTERNS.md](./docs/QUERY_PATTERNS.md)</sup>

### Query predicates

```text
#eq? / #not-eq?         Value equality check
#has-parent?            Parent node type check
#match? / #not-match?   Regex match
#select-adjacent!       Select contiguous nodes
#set!                   Metadata side‑effect
#strip!                 Regex text removal
```

---

## 🌐 Supported Languages

The **Go binary** supports 30+ languages via the `.scm` query corpus:

```
ada  c  cpp  csharp  css  dart  go  hcl  html  java  javascript
json  julia  kotlin  latex  markdown  ocaml  ocaml_interface  perl
php  protobuf  python  ruby  rust  shell  svelte  swift  toml
tree_sitter_query  tsx  typescript  vue  yaml
```

The **Python engine** supports any language with an installed `tree-sitter-*`
grammar package — install per-language extras (e.g. `uv sync --extra go --extra rust --extra java`)
or pass `--library` with a compiled grammar `.so`. See `src/core/languages.py`
for the extension map.

---

## 🧪 Testing

```bash
uv sync --all-extras   # installs dev tools + all language grammars
uv run pytest tests/ -q --ignore=tests/parse_test.py   # unit tests for the Python engine
./scripts/test-cov.sh            # coverage report (--html for HTML, --fail-under=N to enforce)
./scripts/test.sh                        # golden tests for the Go binary (needs ./scripts/download_parse.sh)
uv run python tests/parse_test.py --mode all
```

---

## 🤝 Contributing

1. Add test patterns in `tests/test_files/`
2. Inspect the AST with `./parse -file tests/test_files/<file>`
3. Write or update queries in `queries/`
4. Run `./scripts/goldens.sh` to validate
5. Open a PR!

---

<p align="center">
  <sub>Built with ❤️ by <a href="https://khulnasoft.com">KhulnaSoft</a> &amp; contributors · 
  <a href="https://github.com/khulnasoft/khulnasoft-parse/issues">Report issue</a> · 
  <a href="https://khulnasoft.canny.io/feature-requests/">Request feature</a></sub>
</p>
