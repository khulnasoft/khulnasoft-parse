#!/usr/bin/env python3
"""Example: parse a source file with tree-sitter.

Language resolution and parser construction live in ``src.core.languages``;
this module re-exports them for standalone/example usage.
"""

import argparse
import json
from pathlib import Path

from src.core.languages import (
    get_language,
    language_for_path,
    make_parser,
)

# Backward-compatible private alias used by older callers/tests.
_make_parser = make_parser


def node_to_json(node, source_bytes):
    d = {
        "type": node.type,
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
        "start_point": list(node.start_point),
        "end_point": list(node.end_point),
        "is_named": node.is_named,
    }
    if node.child_count == 0:
        text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", "replace")
        d["text"] = text
    if node.child_count > 0:
        d["children"] = [node_to_json(node.child(i), source_bytes) for i in range(node.child_count)]
    return d


def node_to_sexp(node, source_bytes, indent=0):
    pad = "  " * indent
    if node.is_named:
        label = node.type
    else:
        label = f"'{source_bytes[node.start_byte : node.end_byte].decode('utf-8', 'replace')}'"
    if node.child_count == 0:
        text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", "replace")
        return f"{pad}({label} {json.dumps(text)})"
    parts = [f"{pad}({label}"]
    for i in range(node.child_count):
        parts.append(node_to_sexp(node.child(i), source_bytes, indent + 1))
    parts.append(f"{pad})")
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description="Parse source file with tree-sitter")
    parser.add_argument("file", help="Path to source file")
    parser.add_argument("--language", "-l", help="Language name (auto-detected from extension if omitted)")
    parser.add_argument("--library", "-L", help="Path to compiled language .so")
    parser.add_argument("--format", "-f", choices=["json", "sexp"], default="json", help="Output format")
    args = parser.parse_args()

    src_path = Path(args.file)
    source = src_path.read_bytes()

    lang_name = args.language or language_for_path(str(src_path))

    language = get_language(lang_name, args.library)
    parser_inst = make_parser(language)
    tree = parser_inst.parse(source)

    if args.format == "sexp":
        print(node_to_sexp(tree.root_node, source))
    else:
        ast = node_to_json(tree.root_node, source)
        print(json.dumps(ast, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
