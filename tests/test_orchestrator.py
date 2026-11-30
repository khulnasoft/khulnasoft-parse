"""SystemKernel orchestrator coverage: query/tags/explain/traverse/report paths."""
import pytest


@pytest.fixture()
def auth_py(tmp_path):
    f = tmp_path / "auth.py"
    f.write_text(
        "import json\n\n"
        "def authenticate(user, password):\n"
        "    token = make_token(user)\n"
        "    return {'token': token}\n\n"
        "def make_token(user):\n"
        "    return 'tok'\n\n"
        "class AuthError(Exception):\n"
        "    pass\n"
    )
    return str(f)


class TestKernelQuery:
    def test_query_intent(self, kernel, auth_py):
        qr = kernel.query(auth_py, "authentication")
        assert qr.count >= 1
        assert "authenticate" in qr.symbols

    def test_query_unknown_intent(self, kernel, auth_py):
        qr = kernel.query(auth_py, "bogus_intent")
        assert qr.count == 0

    def test_query_symbol(self, kernel, auth_py):
        qr = kernel.query_symbol(auth_py, "token")
        assert qr.count >= 1
        assert any("token" in s for s in qr.symbols)

    def test_query_tag(self, kernel, auth_py):
        qr = kernel.query_tag(auth_py, "authentication")
        assert qr.intent == "tag:authentication"

    def test_query_missing_file(self, kernel):
        qr = kernel.query("/nonexistent.py", "authentication")
        assert qr.error is not None


class TestKernelTags:
    def test_tags_python(self, kernel, auth_py):
        r = kernel.tags(auth_py)
        assert r["error"] is None
        names = {s["name"] for s in r["symbols"]}
        assert "authenticate" in names
        assert r["schema_version"] == "1.0.0"

    def test_tags_missing_file(self, kernel):
        r = kernel.tags("/nonexistent.py")
        assert r["error"] is not None
        assert r["symbols"] == []

    def test_tags_unsupported_language(self, kernel, tmp_path):
        f = tmp_path / "x.unknownext"
        f.write_text("hi")
        r = kernel.tags(str(f))
        # either no queries or language unavailable — must be a clean error
        assert r["error"] is not None or r["symbols"] == []


class TestKernelExplainSummarize:
    def test_explain_dry_run(self, kernel, auth_py):
        out = kernel.explain(auth_py, mode="review")
        assert "dry run" in out.lower() or "REVIEW" in out

    def test_explain_missing_file(self, kernel):
        out = kernel.explain("/nonexistent.py")
        assert "Error" in out

    def test_summarize(self, kernel, auth_py):
        out = kernel.summarize(auth_py)
        assert "File:" in out and "authenticate" in out

    def test_summarize_missing(self, kernel):
        assert "Error" in kernel.summarize("/nonexistent.py")


class TestKernelGraphTraverse:
    def test_graph_traverse_forward(self, kernel, auth_py):
        kernel.analyze(auth_py)
        res = kernel.graph_traverse(auth_py, "authenticate", traversal="forward")
        assert "results" in res or "error" not in res

    def test_graph_traverse_missing_symbol(self, kernel, auth_py):
        res = kernel.graph_traverse(auth_py, "nonexistent_symbol_xyz")
        assert isinstance(res, dict)

    def test_workspace_traverse_no_index(self, kernel):
        res = kernel.workspace_traverse("anything")
        assert "error" in res

    def test_workspace_traverse_with_index(self, kernel, tmp_path):
        a = tmp_path / "a.py"
        b = tmp_path / "b.py"
        a.write_text("def helper():\n    return 1\n")
        b.write_text("from a import helper\n\ndef main():\n    return helper()\n")
        kernel.report(str(tmp_path))
        res = kernel.workspace_traverse("helper", traversal="reverse")
        assert res.get("indexed_files", 0) >= 1


class TestKernelIncremental:
    def test_analyze_incremental(self, kernel, auth_py):
        r1 = kernel.analyze_incremental(auth_py)
        assert r1 is not None
        r2 = kernel.analyze_incremental(auth_py)
        assert r2 is not None

    def test_workspace_analyses(self, kernel, tmp_path):
        (tmp_path / "x.py").write_text("def x():\n    pass\n")
        kernel.report(str(tmp_path))
        analyses, refreshed = kernel.workspace_analyses()
        assert len(analyses) >= 1
        assert isinstance(refreshed, int)


class TestKernelReport:
    def test_report_errors_collected(self, kernel, tmp_path, monkeypatch):
        # unreadable/unsupported file still produces clean report
        (tmp_path / "good.py").write_text("def g():\n    pass\n")
        res = kernel.report(str(tmp_path))
        assert res["files_analyzed"] >= 1
        assert "errors" in res and "files_failed" in res

    def test_report_empty_dir(self, kernel, tmp_path):
        res = kernel.report(str(tmp_path))
        assert res["files_analyzed"] == 0
        assert res["graph"]["nodes"] == []


class TestKernelParseSource:
    def test_parse_source_error_missing(self, kernel):
        ctx = kernel.parse_source("/nonexistent.py")
        assert ctx.has_error()
