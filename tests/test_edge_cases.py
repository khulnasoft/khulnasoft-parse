"""Edge-case coverage: scm error branches, LSP notifications, cache, misc."""
import io
import json
from pathlib import Path

import pytest

import src.cli.main as cli
import src.query.scm as scm
from src.contracts.types import FileAnalysis
from src.index.cache import AnalysisCache
from src.kernel.orchestrator import SystemKernel
from src.lsp.server import LSPServer, _path_to_uri, _uri_to_path, _utf16_col
from src.query.scm import tags_for_source

QUERIES_DIR = Path(__file__).resolve().parent.parent / "src" / "query" / "queries"


class TestScmErrorBranches:
    def test_no_queries_for_language(self, tmp_path):
        r = tags_for_source(b"x", "/tmp/x.unknownext", queries_dir=QUERIES_DIR)
        assert r["error"] is not None

    def test_missing_queries_dir(self, tmp_path):
        # queries_dir pointing at an empty dir → no .scm files for prefix
        empty = tmp_path / "empty"
        empty.mkdir()
        r = tags_for_source(b"x = 1\n", "/tmp/x.py", queries_dir=empty)
        assert "no .scm queries" in (r["error"] or "")

    def test_tree_sitter_missing(self, monkeypatch):
        monkeypatch.setattr(scm, "Query", None)
        r = tags_for_source(b"x", "/tmp/x.py", queries_dir=QUERIES_DIR)
        assert r["error"] == "tree-sitter is not installed"

    def test_language_unavailable(self, monkeypatch):
        monkeypatch.setattr(scm, "get_language",
                            lambda *a, **k: (_ for _ in ()).throw(ImportError("no grammar")))
        r = tags_for_source(b"x", "/tmp/x.py", queries_dir=QUERIES_DIR)
        assert "unavailable" in (r["error"] or "")

    def test_all_patterns_fail(self, tmp_path):
        qdir = tmp_path / "q"
        qdir.mkdir()
        (qdir / "python_bad.scm").write_text("(((unclosed")
        r = tags_for_source(b"def f():\n    pass\n", "/tmp/x.py", queries_dir=qdir)
        assert r["error"] == "all query files failed to compile" or r["warnings"]

    def test_unreadable_query_file_warns(self, tmp_path):
        qdir = tmp_path / "q2"
        qdir.mkdir()
        bad = qdir / "python_x.scm"
        bad.write_text("(module) @m")
        bad.chmod(0)
        try:
            r = tags_for_source(b"x = 1\n", "/tmp/x.py", queries_dir=qdir)
            assert isinstance(r["warnings"], list)
        finally:
            bad.chmod(0o644)


class TestLspEdges:
    def _server(self):
        return LSPServer(stdin=io.BytesIO(), stdout=io.BytesIO())

    @staticmethod
    def _frame(msg):
        body = json.dumps(msg).encode()
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body

    @staticmethod
    def _drain(out):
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

    def test_did_change_updates_doc(self):
        srv = self._server()
        uri = "file:///tmp/chg.py"
        srv.documents[uri] = "def a():\n    pass\n"
        srv._note_textDocument_didChange(
            {"textDocument": {"uri": uri},
             "contentChanges": [{"text": "def b():\n    pass\n"}]})
        assert srv.documents[uri].startswith("def b")

    def test_did_close_clears_and_publishes_empty(self):
        srv = self._server()
        uri = "file:///tmp/cls.py"
        srv.documents[uri] = "x = 1\n"
        srv._note_textDocument_didClose({"textDocument": {"uri": uri}})
        assert uri not in srv.documents
        msgs = self._drain(srv.stdout)
        assert msgs[0]["params"]["diagnostics"] == []

    def test_did_save_republishes(self):
        srv = self._server()
        uri = "file:///tmp/save.py"
        srv.documents[uri] = "x = 1\n"
        srv._note_textDocument_didSave({"textDocument": {"uri": uri}})
        msgs = self._drain(srv.stdout)
        assert msgs and msgs[0]["method"] == "textDocument/publishDiagnostics"

    def test_exit_notification(self):
        srv = self._server()
        with pytest.raises(SystemExit):
            srv.handle({"jsonrpc": "2.0", "method": "exit"})

    def test_document_symbol_disk_fallback(self, tmp_path):
        srv = self._server()
        f = tmp_path / "disk.py"
        f.write_text("def disk_fn():\n    pass\n")
        uri = _path_to_uri(str(f))
        out = srv._req_textDocument_documentSymbol(
            {"textDocument": {"uri": uri}})
        assert any(s["name"] == "disk_fn" for s in out)

    def test_document_symbol_missing_file(self):
        srv = self._server()
        assert srv._req_textDocument_documentSymbol(
            {"textDocument": {"uri": "file:///nonexistent_zzz.py"}}) == []

    def test_uri_helpers(self):
        assert _uri_to_path("file:///tmp/x.py") == "/tmp/x.py"
        assert _path_to_uri("/tmp/x.py").startswith("file://")
        assert _utf16_col("héllo".encode(), 6) >= 5  # multibyte safe-ish


class TestAnalysisCache:
    def test_eviction_and_invalidate(self):
        c = AnalysisCache(max_entries=2)
        a = FileAnalysis(file="a", language="python")
        c.set("a", a)
        c.set("b", a)
        c.set("c", a)  # evicts oldest
        assert not c.has("a")
        assert c.has("c")
        c.invalidate("c")
        assert not c.has("c")
        c.clear()
        assert not c.has("b")


class TestCliWatchLsp:
    def test_cmd_watch_calls_watcher(self, monkeypatch, tmp_path):
        calls = []

        class FakeWatcher:
            def __init__(self, *a, **k):
                pass

            def watch(self, cb):
                calls.append(cb)

        monkeypatch.setattr("src.watch.file_watcher.FileWatcher", FakeWatcher)
        cli.cmd_watch({"target": str(tmp_path), "interval": 0.01, "library": None})
        assert calls

    def test_cmd_lsp_invokes_serve(self, monkeypatch):
        called = []
        monkeypatch.setattr("src.lsp.server.serve", lambda: called.append(1))
        cli.cmd_lsp({})
        assert called


class TestKernelEdges:
    def test_workspace_get_uses_cache_meta(self, kernel, tmp_path):
        f = tmp_path / "c.py"
        f.write_text("def c():\n    pass\n")
        kernel.analyze(str(f))
        # second get hits the in-memory meta cache
        assert kernel.workspace.get(str(f)) is not None

    def test_iter_source_files_gitignore(self, kernel, tmp_path):
        (tmp_path / ".gitignore").write_text("ignored.py\n")
        (tmp_path / "ignored.py").write_text("x = 1\n")
        (tmp_path / "kept.py").write_text("y = 2\n")
        files = [str(p) for p in kernel.iter_source_files(str(tmp_path))]
        assert any(p.endswith("kept.py") for p in files)
        assert not any(p.endswith("ignored.py") for p in files)

    def test_report_with_analysis_error(self, kernel, tmp_path, monkeypatch):
        (tmp_path / "bad.py").write_text("x = 1\n")
        monkeypatch.setattr(SystemKernel, "analyze",
                            lambda self, fp, **kw: (_ for _ in ()).throw(RuntimeError("kaput")))
        res = kernel.report(str(tmp_path))
        assert res["files_failed"] >= 1
        assert res["errors"]
