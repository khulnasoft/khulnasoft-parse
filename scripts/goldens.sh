#!/bin/bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Generate golden test files for all test cases
for test_file in tests/test_files/*; do
    test_file="$(basename "$test_file")"
    echo "$test_file"
    ./parse -file "tests/test_files/$test_file" -use_tags_query -tags_query_dir "queries" > "goldens/$test_file.golden"
done
