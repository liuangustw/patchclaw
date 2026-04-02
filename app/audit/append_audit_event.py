from __future__ import annotations

import json

import app.storage.json_store as store
from app.utils import now_iso


def append_audit_event(patch_id: str, event: str, **fields) -> None:
    audit_path = store.state_root() / "audit" / "PATCH_AUDIT_LOG.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"timestamp": now_iso(), "patch_id": patch_id, "event": event, **fields}
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
