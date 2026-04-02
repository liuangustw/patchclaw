from __future__ import annotations

import app.storage.json_store as store
from app.orchestrator.guards import assert_approval_present


def assert_patch_is_approved_for_execution(patch_id: str) -> None:
    assert_approval_present(patch_id)
    state = store.read_patch_json(patch_id, "PATCH_STATE.json")
    if state["current_state"] not in {
        "APPROVED", "PLANNING", "QUEUED", "RESERVED", "EXECUTING", "VERIFYING", "FINALIZING"
    }:
        raise RuntimeError(
            f"Patch {patch_id} is not in an executable state: {state['current_state']}"
        )
