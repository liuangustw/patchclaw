from __future__ import annotations

from pathlib import Path

import app.storage.json_store as store
from app.domain.contracts import write_json
from app.domain.errors import PatchConflictError
from app.utils import now_iso


def _normalize_repo(repo: str) -> str:
    return str(Path(repo).resolve())


def acquire_patch_locks(patch_id: str, repo: str) -> None:
    repo = _normalize_repo(repo)
    locks = store.read_json_or_default(store.locks_file(), {"locks": []})
    spec = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    requested_paths = set(spec["constraints"]["allowed_paths"])
    for lock in locks["locks"]:
        locked_paths = set(lock["paths"])
        if _normalize_repo(lock["repo"]) == repo and requested_paths.intersection(locked_paths):
            raise PatchConflictError(
                f"Patch {patch_id} conflicts with active lock from {lock['patch_id']}"
            )
    locks["locks"].append({
        "lock_id": f"lock-{patch_id}",
        "patch_id": patch_id,
        "repo": repo,
        "paths": sorted(requested_paths),
        "acquired_at": now_iso(),
    })
    write_json(store.locks_file(), locks)


def release_patch_locks(patch_id: str) -> None:
    locks = store.read_json_or_default(store.locks_file(), {"locks": []})
    locks["locks"] = [x for x in locks["locks"] if x["patch_id"] != patch_id]
    write_json(store.locks_file(), locks)
