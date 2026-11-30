"""Tests for FEAT-004: versioned schemas, SARIF output, LSP server."""
import io
import json
from pathlib import Path

from src.contracts.types import FileAnalysis, QueryResult
from src.contracts.version import SCHEMA_VERSION
from src.lsp.server import LSPServer, _syntax_diagnostics
from src.output.sarif import tags_to_sarif
from src.query.scm import tags_for_source

QUERIES_DIR = Path(__file__).resolve().parent.parent / "src" / "query" / "queries"


class TestVersionedSchemas:
    def test_file_analysis_dict_has_schema_version(self):
        d = FileAnalysis(file="x.py", language="python").to_dict()
        assert d["schema_version"] == SCHEMA_VERSION

    def test_query_result_dict_has_schema_version(self):
        d = QueryResult(intent="x").to_dict()
        assert d["schema_version"] == SCHEMA_VERSION

    def test_tags_result_has_schema_version(self):
        r = tags_for_source(b"def f():\n    pass\n", "/tmp/x.py",
                            queries_dir=QUERIES_DIR)
        assert r["schema_version"] == SCHEMA_VERSION

    def test_schema_files_exist_and_match_version(self):
        schemas = Path(__file__).resolve().parent.parent / "src" / "contracts" / "schemas"
        for name in ("tags", "file-analysis", "query-result"):
            f = schemas / f"{name}-{SCHEMA_VERSION}.schema.json"
            assert f.is_file(), f"missing {f}"
            doc = json.loads(f.read_text())
            assert doc["$id"].endswith(f"{name}-{SCHEMA_VERSION}.schema.json")
            assert doc["properties"]["schema_version"]["const"] == SCHEMA_VERSION


class TestSarif:
    def test_sarif_structure(self):
        tags = {
            "file": "x.ts",
            "error": None,
            "warnings": ["typescript_types.scm pattern 3: Impossible pattern at row 0, column 10"],
        }
        doc = tags_to_sarif(tags)
        assert doc["version"] == "2.1.0"
        run = doc["runs"][0]
        assert run["tool"]["driver"]["name"] == "parse"
        assert len(run["results"]) == 1
        r = run["results"][0]
        assert r["level"] == "warning"
        assert r["ruleId"] == "typescript_types#pattern-3"
        assert r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "x.ts"

    def test_sarif_error_result(self):
        doc = tags_to_sarif({"file": "x.py", "error": "language 'python' unavailable",
                             "warnings": []})
        results = doc["runs"][0]["results"]
        assert len(results) == 1
        assert results[0]["level"] == "error"
        assert results[0]["ruleId"] == "parse.error"

    def test_sarif_rule_dedup(self):
        w = "a.scm pattern 0: bad"
        doc = tags_to_sarif({"file": "f", "error": None, "warnings": [w, w]})
        rules = doc["runs"][0]["tool"]["driver"]["rules"]
        assert len(rules) == 1
        assert len(doc["runs"][0]["results"]) == 2


class _Stream:
    def __init__(self, data=b""):
        self._buf = io.BytesIO(data)

    def readline(self):
        return self._buf.readline()

    def read(self, n):
        return self._buf.read(n)


class TestLSP:
    def _server(self):
        inp = io.BytesIO()
        out = io.BytesIO()
        return LSPServer(stdin=inp, stdout=out), inp, out

    @staticmethod
    def _frame(msg: dict) -> bytes:
        body = json.dumps(msg).encode()
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body

    @staticmethod
    def _drain(out: io.BytesIO) -> list:
        out.seek(0)
        data = out.read()
        out.seek(0)
        out.truncate(0)
        msgs = []
        while data:
            head, _, rest = data.partition(b"\r\n\r\n")
            n = int(head.split(b":")[1])
            msgs.append(json.loads(rest[:n]))
            data = rest[n:]
        return msgs

    def test_initialize(self):
        srv, inp, out = self._server()
        inp.write(self._frame({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"capabilities": {}}}))
        inp.seek(0)
        srv.serve()
        msgs = self._drain(out)
        init = msgs[0]["result"]
        assert init["capabilities"]["documentSymbolProvider"] is True
        assert init["serverInfo"]["name"] == "parse"

    def test_document_symbol_and_diagnostics(self):
        srv, inp, out = self._server()
        src = "def foo():\n    pass\n\nclass Bar:\n    def m(self):\n        pass\n"
        uri = "file:///tmp/x.py"
        msgs_in = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"capabilities": {}}},
            {"jsonrpc": "2.0", "method": "initialized", "params": {}},
            {"jsonrpc": "2.0", "method": "textDocument/didOpen",
             "params": {"textDocument": {"uri": uri, "languageId": "python",
                                          "version": 1, "text": src}}},
            {"jsonrpc": "2.0", "id": 2, "method": "textDocument/documentSymbol",
             "params": {"textDocument": {"uri": uri}}},
            {"jsonrpc": "2.0", "id": 3, "method": "shutdown"},
            {"jsonrpc": "2.0", "method": "exit"},
        ]
        inp.write(b"".join(self._frame(m) for m in msgs_in))
        inp.seek(0)
        srv.serve()
        msgs = self._drain(out)

        diags = [m for m in msgs if m.get("method") == "textDocument/publishDiagnostics"]
        assert diags and diags[0]["params"]["diagnostics"] == []

        sym_resp = next(m for m in msgs if m.get("id") == 2)
        syms = sym_resp["result"]
        names = {s["name"]: s for s in syms}
        assert "foo" in names and "Bar" in names
        bar = names["Bar"]
        assert bar["kind"] == 5  # Class
        assert [c["name"] for c in bar["children"]] == ["m"]

    def test_syntax_error_diagnostic(self):
        diags = _syntax_diagnostics(b"def foo(:\n", "/tmp/x.py", "python")
        assert diags and diags[0]["severity"] == 1
        assert "Missing" in diags[0]["message"] or "Syntax" in diags[0]["message"]

    def test_unknown_method_error(self):
        srv, inp, out = self._server()
        inp.write(self._frame({"jsonrpc": "2.0", "id": 9, "method": "bogus/method"}))
        inp.seek(0)
        srv.serve()
        msgs = self._drain(out)
        assert msgs[0]["error"]["code"] == -32601
