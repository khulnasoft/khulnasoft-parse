"""Language resolution and tree-sitter parser construction.

Single source of truth for mapping file suffixes / language names to
tree-sitter language modules. ``tree_sitter_<name>`` packages must be
installed for each language used (see ``pyproject.toml`` extras).
"""

import importlib
from pathlib import Path

try:
    from tree_sitter import Language, Parser

    _HAS_SET_LANGUAGE = hasattr(Parser, "set_language")
except ImportError:  # pragma: no cover - tree-sitter is a hard dependency
    Language = None  # type: ignore
    Parser = None  # type: ignore
    _HAS_SET_LANGUAGE = False

# File suffix -> tree-sitter language module name (``tree_sitter_<name>``).
EXTENSION_MAP = {
    "py": "python",
    "js": "javascript",
    "jsx": "javascript",
    "mjs": "javascript",
    "cjs": "javascript",
    "ts": "typescript",
    "mts": "typescript",
    "cts": "typescript",
    "tsx": "tsx",
    "go": "go",
    "rb": "ruby",
    "rs": "rust",
    "java": "java",
    "c": "c",
    "h": "c",
    "cpp": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
    "hpp": "cpp",
    "hh": "cpp",
    "c++": "cpp",
    "cs": "c_sharp",
    "kt": "kotlin",
    "kts": "kotlin",
    "php": "php",
    "swift": "swift",
    "sh": "bash",
    "bash": "bash",
    "dart": "dart",
    "html": "html",
    "htm": "html",
    "vue": "vue",
    "proto": "proto",
    "pl": "perl",
    "ex": "elixir",
    "exs": "elixir",
    "hs": "haskell",
    "lua": "lua",
    "ml": "ocaml",
    "scala": "scala",
    "sol": "solidity",
    "tf": "hcl",
    "yaml": "yaml",
    "yml": "yaml",
    "json": "json",
    "md": "markdown",
    "markdown": "markdown",
}

# Aliases for language names passed via --language / -L name position.
LANGUAGE_ALIASES = {
    "csharp": "c_sharp",
    "cplusplus": "cpp",
    "objc": "objective_c",
    "golang": "go",
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "rb": "ruby",
    "rs": "rust",
    "kt": "kotlin",
    "sh": "bash",
    "shell": "bash",
    "tsx": "tsx",
}

DEFAULT_LANGUAGE = "python"

# Languages whose tree-sitter PyPI package / entry point differs from the
# ``tree_sitter_<name>`` convention: language name -> (module, attribute).
_MODULE_ATTR = {
    "tsx": ("tree_sitter_typescript", "language_tsx"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
}


def language_for_path(filepath: str) -> str:
    """Resolve a file path to a tree-sitter language module name."""
    suffix = Path(filepath).suffix.lstrip(".").lower() or DEFAULT_LANGUAGE
    return EXTENSION_MAP.get(suffix, suffix)


def normalize_language_name(name: str) -> str:
    """Normalize an explicit language name (``--language``) to module form."""
    key = name.strip().lower().replace("-", "_")
    return LANGUAGE_ALIASES.get(key, key)


def make_parser(language):
    """Construct a tree-sitter ``Parser`` for the given ``Language``."""
    if _HAS_SET_LANGUAGE:
        p = Parser()
        p.set_language(language)
        return p
    return Parser(language)


def get_language(lang_name: str, lang_lib: str | None = None):
    """Load a tree-sitter ``Language`` by module name or compiled library path.

    ``lang_lib`` may be a path to a compiled ``.so``/``.dylib`` exposing the
    classic ``tree_sitter_<name>`` capsule function.
    """
    lang_name = normalize_language_name(lang_name)
    if lang_lib:
        if _HAS_SET_LANGUAGE:
            return Language(lang_lib, lang_name)  # type: ignore[call-overload]
        import ctypes

        lib = ctypes.CDLL(lang_lib)
        func_name = f"tree_sitter_{lang_name.replace('-', '_')}"
        func = getattr(lib, func_name)
        func.restype = ctypes.py_object
        capsule = func()
        return Language(capsule)
    override = _MODULE_ATTR.get(lang_name)
    if override:
        mod_name, attr = override
        mod = importlib.import_module(mod_name)
        return Language(getattr(mod, attr)())
    mod = importlib.import_module(f"tree_sitter_{lang_name}")
    return Language(mod.language())
