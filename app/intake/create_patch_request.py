from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.utils import next_patch_id, now_iso


def create_patch_request(
    title: str,
    summary: str,
    repo: str = ".",
    priority: int = 50,
    source_refs: list[str] | None = None,
) -> str:
    title = title.strip()
    summary = summary.strip()
    if not title:
        raise ValueError("Patch request title must not be empty")
    if not summary:
        raise ValueError("Patch request summary must not be empty")
    if len(title) > 200:
        raise ValueError("Patch request title must be 200 characters or fewer")
    if not (0 <= priority <= 100):
        raise ValueError(f"priority must be between 0 and 100, got {priority}")

    patch_id = next_patch_id(store.state_root())
    request = {
        "patch_id": patch_id,
        "repo": repo,
        "title": title,
        "feedback_summary": summary,
        "source_refs": source_refs or [],
        "priority": priority,
        "created_at": now_iso(),
    }
    state = {
        "patch_id": patch_id,
        "current_state": "RECEIVED",
        "previous_state": None,
        "allowed_next_states": ["DISTILLING"],
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": now_iso(), "updated_at": now_iso()},
    }
    store.write_patch_json(patch_id, "PATCH_REQUEST.json", request)
    store.write_patch_json(patch_id, "PATCH_STATE.json", state)
    (store.state_root() / "patches" / "by_patch_id" / patch_id / "artifacts" / "diffs").mkdir(
        parents=True, exist_ok=True
    )
    (store.state_root() / "patches" / "by_patch_id" / patch_id / "artifacts" / "logs").mkdir(
        parents=True, exist_ok=True
    )
    append_audit_event(patch_id, "PATCH_REQUEST_CREATED", title=title)
    return patch_id
