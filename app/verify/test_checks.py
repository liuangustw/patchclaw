from __future__ import annotations

from pathlib import Path

import app.storage.json_store as store
import app.utils as utils

# Keep a module-level alias so tests can monkeypatch app.verify.test_checks.run_command
run_command = utils.run_command


def run_required_tests(patch_id: str) -> dict:
    spec = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    workspace_path = Path(txn["workspace_path"])
    commands = spec["constraints"]["required_test_commands"]
    results = []
    overall_ok = True
    for cmd in commands:
        code, stdout, stderr = run_command(["bash", "-lc", cmd], workspace_path)
        results.append({"command": cmd, "exit_code": code, "stdout": stdout, "stderr": stderr})
        if code != 0:
            overall_ok = False
    return {"status": "pass" if overall_ok else "fail", "results": results, "all_passed": overall_ok}
