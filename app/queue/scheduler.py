from __future__ import annotations

from pathlib import Path

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.domain.contracts import write_json
from app.domain.errors import PatchConflictError
from app.execution.create_workspace import create_workspace_and_snapshot
from app.queue.locks import acquire_patch_locks, release_patch_locks
from app.orchestrator.lifecycle import advance_patch_state


def _load_queue() -> dict:
    return store.read_json_or_default(store.queue_file(), {"items": []})


def _write_queue(queue: dict) -> None:
    write_json(store.queue_file(), queue)


def _find_item(queue: dict, patch_id: str) -> dict | None:
    for item in queue["items"]:
        if item["patch_id"] == patch_id:
            return item
    return None


def enqueue_patch(patch_id: str) -> None:
    queue = _load_queue()
    req = store.read_patch_json(patch_id, "PATCH_REQUEST.json")
    spec = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    queue["items"] = [i for i in queue["items"] if i["patch_id"] != patch_id]
    queue["items"].append({
        "patch_id": patch_id,
        "priority": req["priority"],
        "status": "queued",
        "attempt": 0,
        "requested_resources": {
            "repo": req["repo"],
            "paths": spec["constraints"]["allowed_paths"],
        },
    })
    queue["items"].sort(key=lambda x: (-x["priority"], x["patch_id"]))
    _write_queue(queue)
    advance_patch_state(patch_id, "QUEUED")
    append_audit_event(patch_id, "PATCH_ENQUEUED")


def reserve_patch(patch_id: str, repo_root: Path) -> str:
    queue = _load_queue()
    item = _find_item(queue, patch_id)
    if item is None:
        raise ValueError(f"Patch {patch_id} is not in queue")
    if item["status"] != "queued":
        raise ValueError(f"Patch {patch_id} is not queued; current queue status is {item['status']}")

    lock_acquired = False
    txn: dict | None = None

    try:
        acquire_patch_locks(patch_id, item["requested_resources"]["repo"])
        lock_acquired = True
    except PatchConflictError:
        item["status"] = "conflicted"
        _write_queue(queue)
        advance_patch_state(patch_id, "CONFLICTED")
        append_audit_event(patch_id, "PATCH_CONFLICTED")
        raise

    try:
        txn = create_workspace_and_snapshot(patch_id, repo_root)
        advance_patch_state(patch_id, "RESERVED")
        advance_patch_state(patch_id, "EXECUTING")
    except Exception:
        if txn is not None:
            workspace_path = Path(txn["workspace_path"])
            snapshot_path = Path(txn["snapshot_path"])
            if workspace_path.exists():
                import shutil
                shutil.rmtree(workspace_path, ignore_errors=True)
            if snapshot_path.exists():
                import shutil
                shutil.rmtree(snapshot_path, ignore_errors=True)
        if lock_acquired:
            release_patch_locks(patch_id)
        # Best-effort queue state reset so the patch is not stranded as reserved
        item["status"] = "queued"
        _write_queue(queue)
        raise

    item["status"] = "reserved"
    _write_queue(queue)
    append_audit_event(patch_id, "PATCH_RESERVED", reserved_paths=item["requested_resources"]["paths"])
    return patch_id


def run_once(repo_root: Path) -> str | None:
    queue = _load_queue()
    queued = [i for i in queue["items"] if i["status"] == "queued"]
    if not queued:
        return None
    queued.sort(key=lambda x: (-x["priority"], x["patch_id"]))
    return reserve_patch(queued[0]["patch_id"], repo_root)
