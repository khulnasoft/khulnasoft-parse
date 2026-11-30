"""Versioned JSON output contracts (FEAT-004).

Every JSON document emitted by the CLI carries ``schema_version`` so external
consumers can pin parsers to a known shape. JSON Schema documents describing
the outputs live in ``src/contracts/schemas/`` and ship inside the wheel.
"""

SCHEMA_VERSION = "1.0.0"

SCHEMA_BASE = "https://khulnasoft.dev/parse/schemas"

# Logical output names -> schema file stem under schemas/
SCHEMAS = {
    "file-analysis": "file-analysis",
    "tags": "tags",
    "query-result": "query-result",
}


def schema_id(name: str) -> str:
    return f"{SCHEMA_BASE}/{SCHEMAS[name]}-{SCHEMA_VERSION}.schema.json"
