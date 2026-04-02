from __future__ import annotations

import shutil
from pathlib import Path

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.domain.enums import PatchState
from app.domain.errors import InvalidTransitionError


_TERMINAL_STATES = {
    PatchState.COMPLETED.value,
    PatchState.ROLLED_BACK.value,
    PatchState.ESCALATED.value,
    PatchState.CANCELLED.value,
}


def cleanup_patch(patch_id: str, *, remove_snapshot: bool = False) -> dict[str, object]:
    state = store.read_patch_json(patch_id, "PATCH_STATE.json")
    current_state = state["current_state"]
    if current_state not in _TERMINAL_STATES:
        raise InvalidTransitionError(
            f"Cannot cleanup patch {patch_id} while in non-terminal state {current_state}"
        )

    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    workspace_path = Path(txn["workspace_path"])
    snapshot_path = Path(txn["snapshot_path"]) if txn.get("snapshot_path") else None

    cleaned = {"workspace_removed": False, "snapshot_removed": False}

    if workspace_path.exists():
        shutil.rmtree(workspace_path, ignore_errors=True)
        cleaned["workspace_removed"] = True

    if remove_snapshot and snapshot_path and snapshot_path.exists():
        shutil.rmtree(snapshot_path, ignore_errors=True)
        cleaned["snapshot_removed"] = True

    append_audit_event(
        patch_id,
        "PATCH_CLEANED",
        workspace_removed=cleaned["workspace_removed"],
        snapshot_removed=cleaned["snapshot_removed"],
    )
    return {
        "patch_id": patch_id,
        "status": current_state,
        "workspace_path": str(workspace_path),
        "snapshot_path": str(snapshot_path) if snapshot_path else None,
        **cleaned,
    }
