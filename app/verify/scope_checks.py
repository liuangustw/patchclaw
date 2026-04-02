from __future__ import annotations

from pathlib import Path

import app.storage.json_store as store
from app.domain.errors import ConstraintViolationError
import app.utils as utils

# Keep a module-level alias so tests can monkeypatch app.verify.scope_checks.run_command
run_command = utils.run_command


def _parse_numstat(stdout: str) -> tuple[int, int]:
    added = 0
    deleted = 0
    for line in stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        a, d = parts[0], parts[1]
        if a.isdigit():
            added += int(a)
        if d.isdigit():
            deleted += int(d)
    return added, deleted


def _path_matches(path: str, patterns: list[str]) -> bool:
    normalized_path = path.strip()
    for raw_pattern in patterns:
        pattern = raw_pattern.strip()
        if not pattern:
            continue
        prefix = pattern.rstrip("/")
        if normalized_path == prefix or normalized_path.startswith(prefix + "/"):
            return True
    return False


def run_scope_checks(patch_id: str) -> dict:
    spec = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    workspace_path = Path(txn["workspace_path"])
    if not workspace_path.exists():
        raise ConstraintViolationError("Workspace is missing")

    code, stdout, stderr = run_command(["git", "diff", "--name-only", "HEAD"], workspace_path)
    if code != 0:
        raise ConstraintViolationError(f"Could not inspect changed files: {stderr or stdout}")
    changed_paths = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not changed_paths:
        raise ConstraintViolationError("No applied changes found in workspace")

    allowed_patterns = [p.strip() for p in spec["constraints"]["allowed_paths"] if p.strip()]
    forbidden_patterns = [p.strip() for p in spec["constraints"].get("forbidden_paths", []) if p.strip()]

    forbidden = []
    out_of_scope = []
    for path in changed_paths:
        if not _path_matches(path, allowed_patterns):
            out_of_scope.append(path)
        if _path_matches(path, forbidden_patterns):
            forbidden.append(path)

    if forbidden:
        raise ConstraintViolationError(f"Patch touched forbidden paths: {forbidden}")
    if out_of_scope:
        raise ConstraintViolationError(f"Patch touches unapproved paths: {out_of_scope}")

    stats_code, stats_stdout, stats_stderr = run_command(["git", "diff", "--numstat", "HEAD"], workspace_path)
    if stats_code != 0:
        raise ConstraintViolationError(f"Could not inspect diff stats: {stats_stderr or stats_stdout}")
    lines_added, lines_deleted = _parse_numstat(stats_stdout)

    if len(changed_paths) > spec["constraints"]["max_files_changed"]:
        raise ConstraintViolationError("Too many files changed")
    if lines_added > spec["constraints"]["max_lines_added"]:
        raise ConstraintViolationError("Too many lines added")
    if lines_deleted > spec["constraints"]["max_lines_deleted"]:
        raise ConstraintViolationError("Too many lines deleted")

    return {
        "status": "pass",
        "changed_files": sorted(changed_paths),
        "stats": {
            "lines_added": lines_added,
            "lines_deleted": lines_deleted,
        },
    }
