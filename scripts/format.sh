#!/usr/bin/env bash
set -uo pipefail

# Script: Format & Lint-Fix
# Description: Run ruff formatter + ruff --fix over the Python codebase
# Usage: ./scripts/format.sh [paths...]   (default: src tests examples)
#
# Examples:
#   ./scripts/format.sh              # format + lint-fix everything
#   ./scripts/format.sh src/query    # only a subtree

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
cd "$SCRIPT_DIR/.."

TARGETS=("$@")
if [ ${#TARGETS[@]} -eq 0 ]; then
    TARGETS=(src tests examples)
fi

uv run ruff format "${TARGETS[@]}"
uv run ruff check --fix "${TARGETS[@]}"
uv run ruff format --check "${TARGETS[@]}"
uv run ruff check "${TARGETS[@]}"
