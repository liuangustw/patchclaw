from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.domain.errors import ConstraintViolationError
from app.orchestrator.lifecycle import advance_patch_state
from app.utils import now_iso


def approve_patch(
    patch_id: str,
    allowed_paths: list[str],
    required_tests: list[str],
    forbidden_paths: list[str] | None = None,
    max_files_changed: int = 5,
    max_lines_added: int = 200,
    max_lines_deleted: int = 200,
    notes: str = "",
) -> None:
    allowed_paths = [p.strip() for p in allowed_paths if p.strip()]
    if not allowed_paths:
        raise ConstraintViolationError(
            "approve_patch: allowed_paths must contain at least one path. "
            "An empty allowlist would make every scope check fail."
        )
    if max_files_changed < 1:
        raise ConstraintViolationError("max_files_changed must be at least 1")
    if max_lines_added < 0 or max_lines_deleted < 0:
        raise ConstraintViolationError("max_lines_added and max_lines_deleted must be non-negative")

    cleaned_forbidden = [p.strip() for p in (forbidden_paths or []) if p.strip()]
    for p in allowed_paths:
        for fb in cleaned_forbidden:
            if p == fb or p.startswith(fb.rstrip("/") + "/"):
                raise ConstraintViolationError(
                    f"allowed_path '{p}' is also covered by forbidden_path '{fb}'. "
                    "This would make verification always fail."
                )

    draft = store.read_patch_json(patch_id, "PATCH_SPEC_DRAFT.json")
    review = {
        "patch_id": patch_id,
        "decision": "approved",
        "reviewer": "human",
        "notes": notes,
        "approved_constraints_delta": {},
        "timestamp": now_iso(),
    }
    approved = {
        "patch_id": patch_id,
        "problem_statement": draft["problem_statement"],
        "intended_outcome": draft["intended_outcome"],
        "constraints": {
            "allowed_paths": allowed_paths,
            "forbidden_paths": cleaned_forbidden or [".github/workflows/", "infra/"],
            "max_files_changed": max_files_changed,
            "max_lines_added": max_lines_added,
            "max_lines_deleted": max_lines_deleted,
            "allow_new_files": False,
            "allow_dependency_changes": False,
            "allow_schema_changes": False,
            "required_test_commands": [c.strip() for c in required_tests if c.strip()],
        },
        "acceptance_criteria": [
            "Patch stays within approved paths.",
            "Required tests pass.",
            "Patch solves the approved problem statement.",
        ],
        "approved_at": now_iso(),
    }
    store.write_patch_json(patch_id, "REVIEW_DECISION.json", review)
    store.write_patch_json(patch_id, "PATCH_SPEC_APPROVED.json", approved)
    advance_patch_state(patch_id, "APPROVED")
    append_audit_event(patch_id, "PATCH_APPROVED", allowed_paths=allowed_paths)
