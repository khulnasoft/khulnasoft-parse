import os
from pathlib import Path
from typing import Optional

from src.contracts.types import FileAnalysis

from .cache import AnalysisCache
from .store import AnalysisStore

PARSEABLE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".go",
    ".rb",
    ".java",
    ".rs",
    ".c",
    ".cpp",
    ".cs",
    ".kt",
    ".php",
    ".swift",
    ".vue",
}


class WorkspaceIndex:
    def __init__(self, root: str | None = None, db_path: str | None = None):
        self.root = Path(root or os.getcwd()).resolve()
        self.store = AnalysisStore(db_path=db_path)
        self.cache = AnalysisCache()
        self._meta: dict[str, tuple[float, int]] = {}

    @staticmethod
    def _stat(filepath: str) -> Optional[tuple[float, int]]:
        try:
            st = os.stat(filepath)
            return (st.st_mtime, st.st_size)
        except OSError:
            return None

    def index_file(self, filepath: str, analysis: FileAnalysis) -> None:
        meta = self._stat(filepath)
        self.cache.set(filepath, analysis)
        if meta is not None:
            self._meta[filepath] = meta
            self.store.store(analysis, mtime=meta[0], size=meta[1])
        else:
            self.store.store(analysis)

    def index_many(self, items: list[tuple[str, FileAnalysis]]) -> None:
        rows = []
        for filepath, analysis in items:
            meta = self._stat(filepath)
            self.cache.set(filepath, analysis)
            if meta is not None:
                self._meta[filepath] = meta
                rows.append((analysis, meta[0], meta[1]))
            else:
                rows.append((analysis, 0.0, 0))
        self.store.store_many(rows)

    def get(self, filepath: str) -> Optional[FileAnalysis]:
        meta = self._stat(filepath)
        if meta is None:
            return None
        if self._meta.get(filepath) == meta:
            cached = self.cache.get(filepath)
            if cached:
                return cached
        stored = self.store.load(filepath, mtime=meta[0], size=meta[1])
        if stored:
            self._meta[filepath] = meta
            self.cache.set(filepath, stored)
        return stored

    def invalidate(self, filepath: str) -> None:
        self.cache.invalidate(filepath)
        self._meta.pop(filepath, None)

    def search_by_tag(self, tag: str) -> list[FileAnalysis]:
        return self.store.search_by_tag(tag)

    def search_by_name(self, name: str) -> list[FileAnalysis]:
        return self.store.search_by_name(name)

    def list_indexed_files(self) -> list[str]:
        return self.store.list_files()

    def is_parseable(self, filepath: str) -> bool:
        return Path(filepath).suffix.lower() in PARSEABLE_EXTENSIONS

    def find_source_files(self) -> list[Path]:
        files: list[Path] = []
        for ext in PARSEABLE_EXTENSIONS:
            files.extend(self.root.rglob(f"*{ext}"))
        return sorted(set(files))
