from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.orchestrator.guards import assert_transition_allowed
from app.orchestrator.transitions import ALLOWED_TRANSITIONS
from app.utils import now_iso


def advance_patch_state(patch_id: str, next_state: str) -> dict:
    state = store.read_patch_json(patch_id, "PATCH_STATE.json")
    current = state["current_state"]
    assert_transition_allowed(current, next_state)

    state.setdefault("lock_status", "unlocked")
    state.setdefault("owner", None)
    state.setdefault("attempt", 0)
    state.setdefault("timestamps", {})

    state["previous_state"] = current
    state["current_state"] = next_state
    state["allowed_next_states"] = sorted(list(ALLOWED_TRANSITIONS.get(next_state, set())))
    state["timestamps"]["updated_at"] = now_iso()
    store.write_patch_json(patch_id, "PATCH_STATE.json", state)
    append_audit_event(patch_id, "STATE_TRANSITION", from_state=current, to_state=next_state)
    return state
