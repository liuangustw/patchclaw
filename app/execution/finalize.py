from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.domain.errors import VerificationFailedError
from app.orchestrator.lifecycle import advance_patch_state
from app.queue.locks import release_patch_locks
from app.utils import now_iso


def finalize_patch(patch_id: str) -> None:
    result = store.read_patch_json(patch_id, "PATCH_RESULT.json")
    if result["verification"]["status"] != "pass":
        raise VerificationFailedError("Cannot finalize; verification did not pass")

    advance_patch_state(patch_id, "FINALIZING")
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    txn["ended_at"] = now_iso()
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", txn)
    release_patch_locks(patch_id)
    advance_patch_state(patch_id, "COMPLETED")
    append_audit_event(patch_id, "PATCH_FINALIZED")
