"""Minimal LSP server over stdio (FEAT-004).

Implements the subset of the Language Server Protocol needed for editor
outline + diagnostics:

- ``initialize`` / ``shutdown`` / ``exit`` lifecycle
- ``textDocument/didOpen`` / ``didChange`` (full sync) / ``didClose`` /
  ``didSave`` → ``textDocument/publishDiagnostics``
- ``textDocument/documentSymbol`` → hierarchical ``DocumentSymbol`` built
  from the ``.scm`` tag corpus

Run with ``parse lsp``. The server speaks standard LSP framing
(``Content-Length`` headers) on stdin/stdout.
"""

import json
import sys
from pathlib import Path
from typing import Any, Optional
from urllib.parse import unquote, urlparse

PROTOCOL_VERSION = "3.17.0"
SERVER_INFO = {"name": "parse", "version": "0.2.0"}

# LSP SymbolKind values for the kinds emitted by the .scm corpus.
_SYMBOL_KIND = {
    "file": 1,
    "module": 2,
    "namespace": 3,
    "package": 4,
    "class": 5,
    "method": 6,
    "property": 7,
    "field": 8,
    "constructor": 9,
    "enum": 10,
    "interface": 11,
    "function": 12,
    "variable": 13,
    "constant": 14,
    "struct": 23,
    "event": 24,
    "operator": 25,
    "type": 23,
}

# Tag kinds that are references/usages rather than outline entries.
_NON_OUTLINE_KINDS = {"import", "call", "reference", "unknown"}

_CAPABILITIES = {
    "textDocumentSync": 1,  # full
    "documentSymbolProvider": True,
}


def _read_message(stream) -> Optional[dict]:
    """Read one LSP framed message; return None on EOF."""
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            break
        if b":" in line:
            k, _, v = line.partition(b":")
            headers[k.decode("ascii", "replace").strip().lower()] = v.decode("ascii", "replace").strip()
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = stream.read(length)
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _send_message(msg: dict, stream) -> None:
    body = json.dumps(msg).encode("utf-8")
    stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    stream.flush()


def _respond(msg: dict, result: Any, stream) -> None:
    _send_message({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}, stream)


def _respond_error(msg: dict, code: int, message: str, stream) -> None:
    _send_message({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": code, "message": message}}, stream)


def _uri_to_path(uri: str) -> str:
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        return unquote(parsed.path)
    return uri


def _path_to_uri(path: str) -> str:
    from urllib.parse import quote

    return "file://" + quote(str(Path(path).resolve()))


# ---------------------------------------------------------------------------
# Analysis helpers (work on in-memory text, not the filesystem)
# ---------------------------------------------------------------------------


def _utf16_col(line_bytes: bytes, col_bytes: int) -> int:
    """Convert a tree-sitter byte column to an LSP UTF-16 code-unit column."""
    try:
        text = line_bytes[:col_bytes].decode("utf-8", "replace")
    except Exception:
        return col_bytes
    return len(text.encode("utf-16-le")) // 2


def _position(lines: list[bytes], row: int, col_bytes: int) -> dict:
    line = lines[row] if 0 <= row < len(lines) else b""
    return {"line": row, "character": _utf16_col(line, col_bytes)}


def _range(lines: list[bytes], start: dict, end: dict) -> dict:
    return {
        "start": _position(lines, start.get("row", 0), start.get("col", 0)),
        "end": _position(lines, end.get("row", 0), end.get("col", 0)),
    }


def _syntax_diagnostics(source: bytes, filepath: str, language: Optional[str]) -> list[dict]:
    """Diagnostics for tree-sitter ERROR / missing nodes."""
    from src.core.languages import get_language, make_parser

    try:
        lang = get_language(language or _language_for(filepath), None)
        tree = make_parser(lang).parse(source)
    except Exception:
        return []

    lines = source.split(b"\n")
    diags: list[dict] = []

    def visit(node) -> None:
        if node.type == "ERROR":
            diags.append(
                {
                    "range": _range(
                        lines,
                        {"row": node.start_point.row, "col": node.start_point.column},
                        {"row": node.end_point.row, "col": node.end_point.column},
                    ),
                    "severity": 1,
                    "source": "parse",
                    "message": "Syntax error",
                }
            )
            return  # children are subsumed by the error region
        if node.is_missing:
            diags.append(
                {
                    "range": _range(
                        lines,
                        {"row": node.start_point.row, "col": node.start_point.column},
                        {"row": node.end_point.row, "col": node.end_point.column},
                    ),
                    "severity": 1,
                    "source": "parse",
                    "message": f"Missing '{node.type}'",
                }
            )
        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return diags


def _language_for(filepath: str) -> str:
    from src.core.languages import language_for_path

    return language_for_path(filepath)


def _tags_for_text(text: str, filepath: str) -> dict:
    from src.query.scm import tags_for_source

    return tags_for_source(text.encode("utf-8"), filepath)


# ---------------------------------------------------------------------------
# documentSymbol
# ---------------------------------------------------------------------------


def _symbol_kind(kind: str) -> int:
    return _SYMBOL_KIND.get(kind, 13)  # Variable fallback


def _build_document_symbols(symbols: list[dict], lines: list[bytes]) -> list[dict]:
    """Nest tagged symbols by span containment into DocumentSymbol trees."""
    items = [s for s in symbols if s.get("kind") not in _NON_OUTLINE_KINDS and s.get("name")]
    if len(items) > 2000:
        items = items[:2000]

    def span(s):
        return ((s["start"]["row"], s["start"]["col"]), (s["end"]["row"], s["end"]["col"]))

    # parent = smallest strictly-enclosing symbol
    parents: dict[int, Optional[int]] = {}
    for i, s in enumerate(items):
        (sr, sc), (er, ec) = span(s)
        best = None
        best_area = None
        for j, t in enumerate(items):
            if i == j:
                continue
            (tr, tc), (ter, tec) = span(t)
            if (tr, tc) <= (sr, sc) and (er, ec) <= (ter, tec) and span(t) != span(s):
                area = (ter - tr) * 100000 + (tec - tc)
                if best_area is None or area < best_area:
                    best, best_area = j, area
        parents[i] = best

    children: dict[int, list[int]] = {}
    roots: list[int] = []
    for i, p in parents.items():
        if p is None:
            roots.append(i)
        else:
            children.setdefault(p, []).append(i)
    for kids in children.values():
        kids.sort(key=lambda c: (items[c]["start"]["row"], items[c]["start"]["col"]))
    roots.sort(key=lambda c: (items[c]["start"]["row"], items[c]["start"]["col"]))

    def to_doc_symbol(i: int) -> dict:
        s = items[i]
        rng = _range(lines, s["start"], s["end"])
        return {
            "name": s["name"],
            "detail": s.get("kind", ""),
            "kind": _symbol_kind(s.get("kind", "")),
            "range": rng,
            "selectionRange": rng,
            "children": [to_doc_symbol(c) for c in children.get(i, [])],
        }

    return [to_doc_symbol(i) for i in roots]


# ---------------------------------------------------------------------------
# Server loop
# ---------------------------------------------------------------------------


class LSPServer:
    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin or sys.stdin.buffer
        self.stdout = stdout or sys.stdout.buffer
        self.documents: dict[str, str] = {}

    # -- handlers ---------------------------------------------------------

    def handle(self, msg: dict) -> None:
        method = msg.get("method")
        params = msg.get("params") or {}
        mid = msg.get("id")

        if method is None:
            return  # response to a server request — ignored
        if mid is None:
            self._notify(method, params)  # notification
            return

        handler = getattr(self, f"_req_{method.replace('/', '_').replace('.', '_')}", None)
        if handler is None:
            _respond_error(msg, -32601, f"Method not found: {method}", self.stdout)
            return
        try:
            _respond(msg, handler(params), self.stdout)
        except Exception as e:  # noqa: BLE001 — never crash the server loop
            _respond_error(msg, -32603, str(e), self.stdout)

    def _notify(self, method: str, params: dict) -> None:
        handler = getattr(self, f"_note_{method.replace('/', '_').replace('.', '_')}", None)
        if handler:
            handler(params)

    # requests
    def _req_initialize(self, params: dict) -> dict:
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": _CAPABILITIES,
            "serverInfo": SERVER_INFO,
        }

    def _req_shutdown(self, params: dict) -> None:
        return None

    def _req_textDocument_documentSymbol(self, params: dict) -> list:
        doc = params.get("textDocument", {})
        uri = doc.get("uri", "")
        text = self.documents.get(uri)
        if text is None:
            path = _uri_to_path(uri)
            try:
                text = Path(path).read_text(encoding="utf-8")
            except OSError:
                return []
        filepath = _uri_to_path(uri)
        source = text.encode("utf-8")
        lines = source.split(b"\n")
        try:
            tags = _tags_for_text(text, filepath)
        except Exception:
            return []
        if tags.get("error"):
            return []
        return _build_document_symbols(tags.get("symbols") or [], lines)

    # notifications
    def _note_textDocument_didOpen(self, params: dict) -> None:
        td = params.get("textDocument", {})
        uri = td.get("uri", "")
        self.documents[uri] = td.get("text", "")
        self._publish_diagnostics(uri)

    def _note_textDocument_didChange(self, params: dict) -> None:
        td = params.get("textDocument", {})
        uri = td.get("uri", "")
        changes = params.get("contentChanges") or []
        if changes:
            # full sync: last change carries the whole document
            self.documents[uri] = changes[-1].get("text", self.documents.get(uri, ""))
        self._publish_diagnostics(uri)

    def _note_textDocument_didClose(self, params: dict) -> None:
        uri = (params.get("textDocument") or {}).get("uri", "")
        self.documents.pop(uri, None)
        _send_message(
            {"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": []}},
            self.stdout,
        )

    def _note_textDocument_didSave(self, params: dict) -> None:
        uri = (params.get("textDocument") or {}).get("uri", "")
        if uri:
            self._publish_diagnostics(uri)

    def _note_exit(self, params: dict) -> None:
        raise SystemExit(0)

    def _publish_diagnostics(self, uri: str) -> None:
        text = self.documents.get(uri)
        if text is None:
            return
        filepath = _uri_to_path(uri)
        diags = _syntax_diagnostics(text.encode("utf-8"), filepath, _language_for(filepath))
        _send_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/publishDiagnostics",
                "params": {"uri": uri, "diagnostics": diags},
            },
            self.stdout,
        )

    # -- main loop ---------------------------------------------------------

    def serve(self) -> None:
        while True:
            msg = _read_message(self.stdin)
            if msg is None:
                return
            if msg.get("method") == "exit":
                return
            try:
                self.handle(msg)
            except SystemExit:
                raise
            except Exception:
                continue


def serve() -> None:
    LSPServer().serve()
