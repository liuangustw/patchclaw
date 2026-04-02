from __future__ import annotations

import shutil
from pathlib import Path

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.orchestrator.lifecycle import advance_patch_state
from app.queue.locks import release_patch_locks


def rollback_patch(patch_id: str) -> None:
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    workspace_path = Path(txn["workspace_path"])

    if txn.get("snapshot_path"):
        snapshot_path = Path(txn["snapshot_path"])
    else:
        # Backward-compat fallback for transactions written before snapshot_path was recorded
        snapshot_path = Path(store.ROOT) / ".patchclaw" / "snapshots" / patch_id

    if workspace_path.exists():
        shutil.rmtree(workspace_path)
    if snapshot_path.exists():
        shutil.copytree(snapshot_path, workspace_path)

    release_patch_locks(patch_id)
    advance_patch_state(patch_id, "ROLLED_BACK")
    append_audit_event(patch_id, "PATCH_ROLLED_BACK")
