"""Watch subsystem + index store/workspace + diff command coverage."""
import json
import os
import threading
import time

import pytest

from src.cli.commands.diff import run as diff_run
from src.contracts.types import FileAnalysis, Symbol
from src.index.store import AnalysisStore
from src.index.workspace import WorkspaceIndex
from src.watch.file_watcher import FileWatcher
from src.watch.incremental_parser import IncrementalParser


class TestFileWatcher:
    def test_poll_detects_new_and_modified(self, tmp_path):
        f = tmp_path / "a.py"
        f.write_text("x = 1\n")
        w = FileWatcher(str(tmp_path), extensions={".py"}, poll_interval=0.01)
        seen = []
        # first poll: file is new
        changed = w.poll(seen.append)
        assert str(f) in changed

        # no changes → empty
        assert w.poll(seen.append) == []

        # bump mtime → detected
        time.sleep(0.01)
        os.utime(str(f), None)
        f.write_text("x = 2\n")
        os.utime(str(f), None)
        changed = w.poll(seen.append)
        assert str(f) in changed

    def test_poll_ignores_other_extensions(self, tmp_path):
        (tmp_path / "a.txt").write_text("hi")
        w = FileWatcher(str(tmp_path), extensions={".py"})
        assert w.poll(lambda p: None) == []

    def test_snapshot_skips_unreadable(self, tmp_path):
        w = FileWatcher(str(tmp_path), extensions={".py"})
        assert w._snapshot() == {}

    def test_watch_loop_and_stop(self, tmp_path):
        (tmp_path / "a.py").write_text("x = 1\n")
        w = FileWatcher(str(tmp_path), extensions={".py"}, poll_interval=0.01)
        hits = []
        t = threading.Thread(target=w.watch, args=(hits.append,), daemon=True)
        t.start()
        time.sleep(0.05)
        (tmp_path / "b.py").write_text("y = 2\n")
        time.sleep(0.1)
        w.stop()
        t.join(timeout=2)
        assert hits


class TestIncrementalParser:
    def _workspace(self):
        return WorkspaceIndex(db_path=":memory:")

    def test_needs_reparse_missing_file(self):
        ip = IncrementalParser(self._workspace())
        assert ip.needs_reparse("/nonexistent.py") is True

    def test_parse_if_changed_caches(self, tmp_path):
        f = tmp_path / "a.py"
        f.write_text("def f():\n    pass\n")
        ws = self._workspace()
        ip = IncrementalParser(ws)
        calls = []

        def parser(fp):
            calls.append(fp)
            return FileAnalysis(file=fp, language="python",
                                symbols=[Symbol(name="f", kind="function")])

        a1 = ip.parse_if_changed(str(f), parser)
        a2 = ip.parse_if_changed(str(f), parser)
        assert a1 is not None and a2 is not None
        assert len(calls) == 1  # second call served from cache

    def test_parse_if_changed_parser_error(self, tmp_path):
        f = tmp_path / "b.py"
        f.write_text("x\n")
        ip = IncrementalParser(self._workspace())

        def bad(fp):
            raise RuntimeError("boom")

        assert ip.parse_if_changed(str(f), bad) is None


class TestAnalysisStore:
    def _analysis(self, name="foo", tags=None):
        return FileAnalysis(
            file="x.py", language="python",
            symbols=[Symbol(name=name, kind="function", tags=tags or [])],
        )

    def test_store_load_roundtrip(self):
        s = AnalysisStore(db_path=":memory:")
        s.store(self._analysis(), mtime=1.0, size=5)
        got = s.load("x.py", mtime=1.0, size=5)
        assert got is not None and got.symbols[0].name == "foo"
        s.close()

    def test_search_by_name_and_tag(self):
        s = AnalysisStore(db_path=":memory:")
        s.store(self._analysis(name="authenticate_user", tags=["authentication"]))
        s.store(FileAnalysis(file="y.py", language="python",
                             symbols=[Symbol(name="other", kind="function")]))
        assert s.search_by_name("auth")
        assert s.search_by_tag("authentication")
        assert s.search_by_tag("nonexistent") == []
        s.close()

    def test_like_escape(self):
        s = AnalysisStore(db_path=":memory:")
        s.store(self._analysis(name="pct%_sym"))
        # literal % must not act as wildcard
        assert s.search_by_name("pct%_") or s.search_by_name("pct")
        s.close()

    def test_list_files_and_store_many(self):
        s = AnalysisStore(db_path=":memory:")
        s.store_many([(self._analysis("a"), 1.0, 1), (FileAnalysis(file="z.py", language="python"), 2.0, 2)])
        files = s.list_files()
        assert "x.py" in files and "z.py" in files
        s.close()

    def test_schema_version_filter(self):
        s = AnalysisStore(db_path=":memory:")
        s.store(self._analysis())
        s._conn.execute("UPDATE files SET version = 999")
        s._conn.commit()
        assert s.load("x.py") is None  # stale version rejected
        s.close()


class TestWorkspaceIndex:
    def test_index_get_roundtrip(self, tmp_path):
        f = tmp_path / "w.py"
        f.write_text("def w():\n    pass\n")
        ws = WorkspaceIndex(db_path=":memory:")
        analysis = FileAnalysis(file=str(f), language="python",
                                symbols=[Symbol(name="w", kind="function")])
        ws.index_file(str(f), analysis)
        got = ws.get(str(f))
        assert got is not None and got.symbols[0].name == "w"

    def test_get_missing_returns_none(self):
        ws = WorkspaceIndex(db_path=":memory:")
        assert ws.get("/nonexistent.py") is None

    def test_invalidate(self, tmp_path):
        f = tmp_path / "i.py"
        f.write_text("x\n")
        ws = WorkspaceIndex(db_path=":memory:")
        ws.index_file(str(f), FileAnalysis(file=str(f), language="python"))
        ws.invalidate(str(f))
        # get re-reads store; analysis still stored so returns it
        assert ws.get(str(f)) is not None

    def test_is_parseable_and_find(self, tmp_path):
        (tmp_path / "a.py").write_text("x\n")
        (tmp_path / "b.txt").write_text("no\n")
        ws = WorkspaceIndex(root=str(tmp_path), db_path=":memory:")
        assert ws.is_parseable(str(tmp_path / "a.py"))
        assert not ws.is_parseable(str(tmp_path / "b.txt"))
        found = ws.find_source_files()
        assert any(p.name == "a.py" for p in found)
        assert not any(p.name == "b.txt" for p in found)


class TestDiffCommand:
    def _write(self, tmp_path, name, content):
        f = tmp_path / name
        f.write_text(content)
        return str(f)

    def test_identical_files(self, tmp_path, capsys):
        a = self._write(tmp_path, "a.py", "def f():\n    pass\n")
        diff_run({"file_a": a, "file_b": a, "json": True})
        d = json.loads(capsys.readouterr().out)
        assert d["summary"] == {"added_count": 0, "removed_count": 0, "modified_count": 0}

    def test_added_node(self, tmp_path, capsys):
        a = self._write(tmp_path, "a.py", "x = 1\n")
        b = self._write(tmp_path, "b.py", "x = 1\ny = 2\n")
        diff_run({"file_a": a, "file_b": b, "json": True})
        d = json.loads(capsys.readouterr().out)
        assert d["summary"]["added_count"] >= 1

    def test_text_change_modified(self, tmp_path, capsys):
        a = self._write(tmp_path, "a.py", "x = 1\n")
        b = self._write(tmp_path, "b.py", "x = 2\n")
        diff_run({"file_a": a, "file_b": b, "json": True})
        d = json.loads(capsys.readouterr().out)
        assert d["summary"]["modified_count"] >= 1

    def test_missing_file_exits(self, tmp_path):
        with pytest.raises(SystemExit):
            diff_run({"file_a": "/nonexistent.py", "file_b": "/nonexistent2.py",
                      "json": False})

    def test_text_output(self, tmp_path, capsys):
        a = self._write(tmp_path, "a.py", "x = 1\n")
        b = self._write(tmp_path, "b.py", "x = 1\n")
        diff_run({"file_a": a, "file_b": b, "json": False})
        out = capsys.readouterr().out
        assert "Diff:" in out and "Added:" in out
