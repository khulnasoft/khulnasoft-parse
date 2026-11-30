#!/usr/bin/env bash
set -uo pipefail

# Script: Test Coverage
# Description: Run the pytest suite with coverage reporting for src/
# Usage: ./scripts/test-cov.sh [pytest args...]
#
# Examples:
#   ./scripts/test-cov.sh                    # terminal summary
#   ./scripts/test-cov.sh --html             # + HTML report in htmlcov/
#   ./scripts/test-cov.sh --fail-under=80    # enforce a coverage floor

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
cd "$SCRIPT_DIR/.."

EXTRA_ARGS=()
if [ "${1:-}" = "--html" ]; then
    EXTRA_ARGS+=(--cov-report=html:htmlcov)
    shift
fi

uv run pytest tests/ -q --ignore=tests/parse_test.py \
    --cov=src --cov-report=term-missing "${EXTRA_ARGS[@]}" "$@"
