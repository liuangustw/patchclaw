from __future__ import annotations

import app.storage.json_store as store
from app.domain.errors import ApprovalRequiredError, InvalidTransitionError
from app.orchestrator.transitions import ALLOWED_TRANSITIONS


def assert_transition_allowed(current_state: str, next_state: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current_state, set())
    if next_state not in allowed:
        raise InvalidTransitionError(f"Invalid transition: {current_state} -> {next_state}")


def assert_approval_present(patch_id: str) -> None:
    review = store.patch_file(patch_id, "REVIEW_DECISION.json")
    approved = store.patch_file(patch_id, "PATCH_SPEC_APPROVED.json")
    if not review.exists() or not approved.exists():
        raise ApprovalRequiredError(f"Patch {patch_id} is missing approval artifacts")
