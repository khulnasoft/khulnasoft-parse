import difflib
import json

from src.core.parser import ASTNode
from src.kernel.orchestrator import SystemKernel

kernel = SystemKernel()


def _key(node: ASTNode) -> str:
    if node.text is not None:
        return f"{node.type}\x00{node.text}"
    return node.type


def _desc(node: ASTNode, path: str) -> dict:
    d = {"path": path, "type": node.type,
         "start_byte": node.start_byte, "end_byte": node.end_byte}
    if node.text is not None:
        d["text"] = node.text
    return d


def _diff(a: ASTNode, b: ASTNode, path: str, out: dict) -> None:
    if a.type != b.type:
        out["modified"].append({"path": path, "a_type": a.type, "b_type": b.type})
        return
    if a.text is not None or b.text is not None:
        if (a.text or "") != (b.text or ""):
            out["modified"].append({"path": path, "type": a.type,
                                    "a": a.text, "b": b.text})
        return

    a_keys = [_key(c) for c in a.children]
    b_keys = [_key(c) for c in b.children]
    matcher = difflib.SequenceMatcher(None, a_keys, b_keys, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                _diff(a.children[i1 + k], b.children[j1 + k],
                      f"{path}/{i1 + k}", out)
        elif tag == "replace":
            paired = min(i2 - i1, j2 - j1)
            for k in range(paired):
                _diff(a.children[i1 + k], b.children[j1 + k],
                      f"{path}/{i1 + k}", out)
            for k in range(paired, i2 - i1):
                out["removed"].append(_desc(a.children[i1 + k], f"{path}/{i1 + k}"))
            for k in range(paired, j2 - j1):
                out["added"].append(_desc(b.children[j1 + k], f"{path}/{j1 + k}"))
        elif tag == "delete":
            for k in range(i1, i2):
                out["removed"].append(_desc(a.children[k], f"{path}/{k}"))
        elif tag == "insert":
            for k in range(j1, j2):
                out["added"].append(_desc(b.children[k], f"{path}/{k}"))


def _parse(filepath: str):
    ctx = kernel.parse_source(filepath)
    if ctx.has_error():
        raise RuntimeError(f"{filepath}: {ctx.error}")
    if not ctx.parse_result:
        raise RuntimeError(f"{filepath}: parse produced no result")
    return ctx.parse_result.root, ctx.language


def run(args: dict) -> None:
    file_a = args.get("file_a") or ""
    file_b = args.get("file_b") or ""

    try:
        root_a, lang_a = _parse(file_a)
        root_b, lang_b = _parse(file_b)
    except RuntimeError as e:
        import sys
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    out: dict = {"added": [], "removed": [], "modified": []}
    _diff(root_a, root_b, "root", out)

    diff = {
        "file_a": file_a,
        "file_b": file_b,
        "language_a": lang_a,
        "language_b": lang_b,
        "added": out["added"],
        "removed": out["removed"],
        "modified": out["modified"],
        "summary": {
            "added_count": len(out["added"]),
            "removed_count": len(out["removed"]),
            "modified_count": len(out["modified"]),
        },
    }
    if args.get("json"):
        print(json.dumps(diff, indent=2))
    else:
        print(f"Diff: {file_a} -> {file_b}")
        print(f"  Added:    {len(out['added'])} nodes")
        print(f"  Removed:  {len(out['removed'])} nodes")
        print(f"  Modified: {len(out['modified'])} nodes")
        for label, items in (("Added", out["added"][:10]),
                             ("Removed", out["removed"][:10]),
                             ("Modified", out["modified"][:10])):
            if items:
                print(f"\n  {label}:")
                for item in items:
                    print(f"    {json.dumps(item, ensure_ascii=False)}")
