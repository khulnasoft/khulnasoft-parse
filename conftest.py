import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.index.workspace import WorkspaceIndex
from src.kernel.orchestrator import SystemKernel


@pytest.fixture()
def kernel():
    return SystemKernel(workspace=WorkspaceIndex(db_path=":memory:"))


@pytest.fixture()
def py_file(tmp_path):
    f = tmp_path / "sample.py"
    f.write_text("def hello():\n    return 1\n\nclass Greeter:\n    def greet(self):\n        return hello()\n")
    return str(f)
