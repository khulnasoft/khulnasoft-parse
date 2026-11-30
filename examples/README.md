# Examples

## Prerequisites

```bash
# from the repo root — installs grammars into the uv-managed env
uv sync --extra python --extra javascript --extra go
# or ad-hoc, without touching the project env:
uv run --with tree-sitter --with tree-sitter-python \
       --with tree-sitter-javascript --with tree-sitter-go \
       python examples/parse_example.py tests/test_files/test.py
```

## Usage

### Parse a source file to JSON AST

```bash
# Auto-detect language from extension
uv run python parse_example.py ../tests/test_files/test.py
uv run python parse_example.py ../tests/test_files/test.js

# Specify language explicitly
uv run python parse_example.py ../tests/test_files/test.py --language python

# S-expression output
uv run python parse_example.py ../tests/test_files/test.py --format sexp

# Use a compiled language .so (classic tree-sitter)
uv run python parse_example.py ../tests/test_files/test.py --library build/my-languages.so
```

### Run the test harness

```bash
# Test the native parse binary (requires ./scripts/download_parse.sh first)
uv run python ../tests/parse_test.py --mode native

# Test the Python parser (requires a compiled tree-sitter language .so)
LANGUAGE_SO=build/my-languages.so uv run python ../tests/parse_test.py --mode python

# Run both (Python portion skipped if LANGUAGE_SO is unset)
uv run python ../tests/parse_test.py --mode all
```
