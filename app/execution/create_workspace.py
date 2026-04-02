from __future__ import annotations

import shutil
from pathlib import Path

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.utils import copy_tree, ensure_git_repo, now_iso


def create_workspace_and_snapshot(patch_id: str, repo_root: Path) -> dict:
    ensure_git_repo(repo_root)
    root = Path(store.ROOT)
    workspace_root = root / ".patchclaw" / "workspaces"
    snapshot_root = root / ".patchclaw" / "snapshots"
    workspace_path = workspace_root / patch_id
    snapshot_path = snapshot_root / patch_id
    copy_tree(repo_root, workspace_path)
    if snapshot_path.exists():
        shutil.rmtree(snapshot_path)
    copy_tree(repo_root, snapshot_path)
    txn = {
        "patch_id": patch_id,
        "workspace_path": str(workspace_path),
        "snapshot_path": str(snapshot_path),
        "snapshot_id": patch_id,
        "branch_name": f"patchclaw/{patch_id}",
        "started_at": now_iso(),
        "ended_at": None,
        "base_commit": None,
        "result_commit": None,
    }
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", txn)
    append_audit_event(patch_id, "WORKSPACE_CREATED", workspace_path=str(workspace_path))
    return txn
