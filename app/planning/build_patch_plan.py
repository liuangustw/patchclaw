from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.approval.approval_gate import assert_patch_is_approved_for_execution
from app.orchestrator.lifecycle import advance_patch_state


def build_patch_plan(patch_id: str) -> dict:
    assert_patch_is_approved_for_execution(patch_id)
    advance_patch_state(patch_id, "PLANNING")
    spec = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    plan = {
        "patch_id": patch_id,
        "planned_steps": [
            "Create isolated workspace",
            "Create snapshot",
            "Apply human-supplied diff",
            "Run scope checks",
            "Run required tests",
            "Finalize or rollback",
        ],
        "expected_paths": spec["constraints"]["allowed_paths"],
        "verification_plan": {
            "syntax": [],
            "build": [],
            "tests": spec["constraints"]["required_test_commands"],
        },
    }
    store.write_patch_json(patch_id, "PATCH_PLAN.json", plan)
    append_audit_event(patch_id, "PATCH_PLAN_CREATED")
    return plan
