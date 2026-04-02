from __future__ import annotations

from pathlib import Path

from app.domain.contracts import write_json
from app.storage.json_store import project_file
from app.utils import now_iso


def refresh_project_baseline(repo_root: Path) -> None:
    nodes = []
    edges = []
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {".git", ".patchclaw", "state", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        rel = path.relative_to(repo_root).as_posix()
        kind = "test_file" if rel.startswith("tests/") or "/tests/" in rel else "file"
        nodes.append({"id": rel, "kind": kind, "path": rel, "metadata": {}})
    project_graph = {"generated_at": now_iso(), "nodes": nodes, "edges": edges}
    module_index = {"modules": []}
    test_index = {"mappings": []}
    repo_policy = {"forbidden_paths": [".github/workflows/", "infra/"], "sensitive_paths": ["migrations/"], "notes": []}

    write_json(project_file("PROJECT_GRAPH.json"), project_graph)
    write_json(project_file("MODULE_INDEX.json"), module_index)
    write_json(project_file("TEST_INDEX.json"), test_index)
    write_json(project_file("REPO_POLICY.json"), repo_policy)
