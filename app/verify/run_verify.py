from __future__ import annotations

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.orchestrator.lifecycle import advance_patch_state
from app.utils import now_iso
from app.verify.scope_checks import run_scope_checks
from app.verify.test_checks import run_required_tests


def run_verification(patch_id: str) -> dict:
    advance_patch_state(patch_id, "VERIFYING")
    findings = []
    failed_stage = None

    try:
        scope = run_scope_checks(patch_id)
    except Exception as e:
        scope = {"status": "fail", "changed_files": [], "stats": {}}
        failed_stage = "scope_checks"
        findings.append({"code": "SCOPE_CHECK_FAILED", "message": str(e), "severity": "critical"})

    tests = {"status": "skipped", "results": []}
    if failed_stage is None:
        tests = run_required_tests(patch_id)
        if tests["status"] != "pass":
            failed_stage = "test_checks"
            findings.append({"code": "TESTS_FAILED", "message": "Required tests failed", "severity": "high"})

    status = "pass" if failed_stage is None else "fail"
    summary = "Verification passed" if status == "pass" else f"Verification failed at {failed_stage}"
    result = {
        "patch_id": patch_id,
        "status": "completed" if status == "pass" else "failed",
        "summary": summary,
        "verification": {
            "status": status,
            "failed_stage": failed_stage,
            "findings": findings,
            "scope": scope,
            "tests": tests,
        },
        "completed_at": now_iso(),
    }
    store.write_patch_json(patch_id, "PATCH_RESULT.json", result)
    append_audit_event(patch_id, "VERIFICATION_COMPLETED", status=status, failed_stage=failed_stage)
    return result
