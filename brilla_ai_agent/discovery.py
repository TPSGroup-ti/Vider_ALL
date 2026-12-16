"""Static, non-executing repository discovery for Brilla."""
from __future__ import annotations

import ast
from collections import defaultdict
from typing import Mapping

MAX_FILE_BYTES = 2_000_000
MAX_FILES = 5_000


def discover_repository(files: Mapping[str, str]) -> dict:
    if len(files) > MAX_FILES:
        raise ValueError("repository snapshot exceeds file limit")
    modules = defaultdict(lambda: {"files": 0, "capabilities": set()})
    routes = []
    python_files = 0
    total_bytes = 0
    for path, source in files.items():
        if not path.endswith(".py"):
            continue
        encoded = source.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("repository file exceeds size limit")
        total_bytes += len(encoded)
        if total_bytes > 20_000_000:
            raise ValueError("repository snapshot exceeds total size limit")
        python_files += 1
        parts = path.replace("\\", "/").split("/")
        module = parts[0] if len(parts) > 1 else "repository-root"
        modules[module]["files"] += 1
        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError:
            modules[module]["capabilities"].add("contains_unparsed_python")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = node.name.lower()
                if any(term in name for term in ("agent", "plan", "memory", "search", "embed", "workflow", "discover")):
                    modules[module]["capabilities"].add("code:" + name)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in {"get", "post", "put", "delete", "patch"} and node.args:
                    owner = node.func.value
                    if isinstance(owner, ast.Name) and owner.id == "app" and isinstance(node.args[0], ast.Constant):
                        if isinstance(node.args[0].value, str):
                            routes.append(node.args[0].value)
    systems = []
    for name, data in sorted(modules.items()):
        systems.append({
            "name": name,
            "description": "Discovered repository component",
            "capabilities": sorted(data["capabilities"]) + ["python_module"],
            "file_count": data["files"],
            "source": "static_repository_scan",
        })
    return {
        "systems": systems,
        "api_routes": sorted(set(routes)),
        "summary": {
            "python_files": python_files,
            "components": len(systems),
            "api_routes": len(set(routes)),
            "bytes_scanned": total_bytes,
        },
    }
