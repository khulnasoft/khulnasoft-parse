"""SARIF 2.1.0 output (FEAT-004).

Converts parse/tag diagnostics into a SARIF log so results can be consumed
by SARIF-compatible tooling (GitHub code scanning, VS Code SARIF viewer,
security dashboards).
"""

import re
from typing import Optional

SARIF_VERSION = "2.1.0"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
TOOL_NAME = "parse"

try:
    from importlib.metadata import version as _pkg_version

    TOOL_VERSION = _pkg_version("khulnasoft-parse")
except Exception:
    TOOL_VERSION = "0.0.0"

# "<file>.scm pattern <n>: <message>" -> rule id "<file-stem>#pattern-<n>"
_WARNING_RE = re.compile(r"^(?P<file>.+?\.scm)\s+pattern\s+(?P<n>\d+):\s*(?P<msg>.*)$")


def _rule_id_for_warning(warning: str) -> str:
    m = _WARNING_RE.match(warning)
    if m:
        stem = m.group("file").rsplit("/", 1)[-1].removesuffix(".scm")
        return f"{stem}#pattern-{m.group('n')}"
    return "query.warning"


def _artifact(uri: str) -> dict:
    return {"artifactLocation": {"uri": uri}}


def tags_to_sarif(tags_result: dict, uri: Optional[str] = None) -> dict:
    """Build a SARIF log from a ``tags_for_source`` result dict.

    ``error`` becomes an error-level result; each entry in ``warnings``
    becomes a warning-level result. Warnings describe query-pattern issues
    (grammar drift, impossible patterns) rather than code defects.
    """
    target = uri or tags_result.get("file") or "unknown"
    rules: dict[str, dict] = {}
    results: list[dict] = []

    def add_result(rule_id: str, level: str, message: str) -> None:
        rules.setdefault(
            rule_id,
            {
                "id": rule_id,
                "name": rule_id.replace("#", "-").replace(".", "-"),
                "shortDescription": {"text": rule_id},
            },
        )
        results.append(
            {
                "ruleId": rule_id,
                "level": level,
                "message": {"text": message},
                "locations": [{"physicalLocation": _artifact(target)}],
            }
        )

    error = tags_result.get("error")
    if error:
        add_result("parse.error", "error", str(error))
    for w in tags_result.get("warnings") or []:
        add_result(_rule_id_for_warning(str(w)), "warning", str(w))

    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": TOOL_VERSION,
                        "informationUri": "https://github.com/khulnasoft/khulnasoft-parse",
                        "rules": sorted(rules.values(), key=lambda r: r["id"]),
                    }
                },
                "results": results,
            }
        ],
    }
