"""CLI command coverage: cmd_parse/inspect/ai/report dispatch + error paths."""
import json

import pytest

import src.cli.main as cli
from src.index.workspace import WorkspaceIndex
from src.kernel.orchestrator import SystemKernel


@pytest.fixture()
def mem_kernel(monkeypatch):
    k = SystemKernel(workspace=WorkspaceIndex(db_path=":memory:"))
    monkeypatch.setattr(cli, "kernel", k)
    return k


@pytest.fixture()
def py_file(tmp_path):
    f = tmp_path / "sample.py"
    f.write_text(
        "import os\n\n"
        "def authenticate(user, password):\n"
        "    return check_db(user)\n\n"
        "class AuthError(Exception):\n"
        "    pass\n"
    )
    return str(f)


def _json_out(capsys):
    return json.loads(capsys.readouterr().out)


class TestCmdParse:
    def test_ast(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "ast", "library": None})
        d = _json_out(capsys)
        assert d["type"] == "module"

    def test_normalized(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "normalized", "library": None})
        assert isinstance(_json_out(capsys), list)

    def test_sexp(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "sexp", "library": None})
        assert "module" in capsys.readouterr().out

    def test_semantic(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "semantic", "library": None})
        d = _json_out(capsys)
        assert d["file"] == py_file
        assert d["schema_version"] == "1.0.0"
        assert d["symbols"]

    def test_tags(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "tags", "library": None,
                       "query_dir": None})
        d = _json_out(capsys)
        assert d["schema_version"] == "1.0.0"
        assert any(s["name"] == "authenticate" for s in d["symbols"])

    def test_sarif(self, mem_kernel, py_file, capsys):
        cli.cmd_parse({"file": py_file, "output": "sarif", "library": None,
                       "query_dir": None})
        d = _json_out(capsys)
        assert d["version"] == "2.1.0"
        assert d["runs"][0]["tool"]["driver"]["name"] == "parse"

    def test_missing_file(self, mem_kernel, capsys):
        with pytest.raises(SystemExit):
            cli.cmd_parse({"file": "/nonexistent/x.py", "output": "ast",
                           "library": None})


class TestCmdInspect:
    def test_ast_mode(self, mem_kernel, py_file, capsys):
        cli.cmd_inspect({"file": py_file, "mode": "ast", "library": None})
        assert _json_out(capsys)["type"] == "module"

    def test_semantic_mode(self, mem_kernel, py_file, capsys):
        cli.cmd_inspect({"file": py_file, "mode": "semantic", "library": None})
        assert _json_out(capsys)["symbols"]

    def test_query_mode(self, mem_kernel, py_file, capsys):
        cli.cmd_inspect({"file": py_file, "mode": "query", "library": None,
                         "query": "intent:authentication"})
        d = _json_out(capsys)
        assert d["intent"] == "authentication"
        assert d["schema_version"] == "1.0.0"

    def test_query_mode_no_query_errors(self, mem_kernel, py_file, capsys):
        with pytest.raises(SystemExit):
            cli.cmd_inspect({"file": py_file, "mode": "query", "library": None,
                             "query": None})

    def test_tags_mode(self, mem_kernel, py_file, capsys):
        cli.cmd_inspect({"file": py_file, "mode": "tags", "library": None,
                         "query_dir": None})
        assert _json_out(capsys)["symbols"]

    def test_search_mode(self, mem_kernel, py_file, capsys):
        mem_kernel.analyze(py_file)  # index the file so workspace search finds it
        cli.cmd_inspect({"file": py_file, "mode": "search", "library": None,
                         "query": "authenticate"})
        d = _json_out(capsys)
        assert d["count"] >= 1

    def test_file_required(self, mem_kernel, capsys):
        with pytest.raises(SystemExit):
            cli.cmd_inspect({"file": None, "mode": "ast", "library": None})


class TestMainDispatch:
    def test_main_parse_tags(self, mem_kernel, py_file, capsys, monkeypatch):
        monkeypatch.setattr("sys.argv",
                            ["parse", "parse", py_file, "-o", "tags"])
        cli.main()
        d = _json_out(capsys)
        assert d["symbols"]

    def test_main_help_exits(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["parse", "--help"])
        with pytest.raises(SystemExit):
            cli.main()

    def test_main_inspect_search(self, mem_kernel, py_file, capsys, monkeypatch):
        mem_kernel.analyze(py_file)
        monkeypatch.setattr("sys.argv",
                            ["parse", "inspect", "--mode", "search",
                             "--query", "authenticate"])
        cli.main()
        d = _json_out(capsys)
        assert d["count"] >= 1


class TestCmdAiReport:
    def test_ai_dry_run(self, mem_kernel, py_file, capsys):
        cli.cmd_ai({"file": py_file, "mode": "explain", "api_key": None,
                    "summary": False, "library": None})
        out = capsys.readouterr().out
        assert "DRY RUN" in out.upper() or "dry run" in out.lower()

    def test_ai_summary(self, mem_kernel, py_file, capsys):
        cli.cmd_ai({"file": py_file, "mode": "explain", "api_key": None,
                    "summary": True, "library": None})
        assert "File:" in capsys.readouterr().out

    def test_report(self, mem_kernel, tmp_path, capsys):
        (tmp_path / "a.py").write_text("def f():\n    pass\n")
        (tmp_path / "b.py").write_text("def g():\n    pass\n")
        cli.cmd_report({"target": str(tmp_path), "library": None})
        d = _json_out(capsys)
        assert d["files_analyzed"] == 2
        assert d["graph"]["nodes"]

    def test_report_skips_non_source(self, mem_kernel, tmp_path, capsys):
        (tmp_path / "notes.txt").write_text("hello")
        cli.cmd_report({"target": str(tmp_path), "library": None})
        assert _json_out(capsys)["files_analyzed"] == 0
