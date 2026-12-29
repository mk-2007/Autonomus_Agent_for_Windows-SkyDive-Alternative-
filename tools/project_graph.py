"""Regenerate the tracked-file and local dependency index for collaborating agents."""

import ast
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = "docs/agents/project-graph.json"


def build():
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    paths = sorted(filter(None, raw.decode().split("\0")))
    modules = {p[:-3].replace("/", ".").removesuffix(".__init__"): p
               for p in paths if p.endswith(".py")}
    edges = set()
    files = []
    for path in paths:
        item = {"path": path}
        files.append(item)
        if not path.endswith((".py", ".rs", ".ps1")):
            continue
        source = (ROOT / path).read_text(encoding="utf-8-sig")
        if path.endswith(".py"):
            tree = ast.parse(source)
            item["definitions"] = sorted(n.name for n in tree.body
                                         if isinstance(n, (ast.FunctionDef, ast.ClassDef)))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    package = path.split("/")[:-node.level] if node.level else []
                    base = ".".join(filter(None, [*package, node.module]))
                    names = [base, *(base + "." + a.name for a in node.names)]
                else:
                    continue
                for name in names:
                    if name in modules and modules[name] != path:
                        edges.add((path, "imports", modules[name]))
            for target in paths:
                if target.endswith(".ps1") and target in source:
                    edges.add((path, "uses script", target))
        elif path.endswith(".rs"):
            item["definitions"] = re.findall(r"^.*?\bfn (\w+)\(", source, re.MULTILINE)
        else:
            item["definitions"] = re.findall(r"^function ([\w-]+)", source, re.MULTILINE)
    edges.update([
        ("assistant/escape.py", "spawns watch-esc", "native/src/escape.rs"),
        ("assistant/window_native.py", "spawns Paint reader", "native/src/main.rs"),
        ("native/src/main.rs", "dispatches watch-esc", "native/src/escape.rs"),
        ("native/Cargo.toml", "builds", "native/src/main.rs"),
        ("native/Cargo.toml", "locks dependencies with", "native/Cargo.lock"),
        ("package.json", "starts", "assistant/__main__.py"),
    ])
    if any(a not in paths or b not in paths for a, _, b in edges):
        raise ValueError("Graph has a missing file endpoint")
    return {"scope": "Git-tracked files, static local imports and selected runtime bindings",
            "files": files, "edges": [
                {"from": a, "relation": relation, "to": b} for a, relation, b in sorted(edges)]}


if __name__ == "__main__":
    (ROOT / OUTPUT).write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
