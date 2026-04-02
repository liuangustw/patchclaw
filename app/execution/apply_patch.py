from __future__ import annotations

import shutil
from pathlib import Path

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.utils import run_command
from app.orchestrator.lifecycle import advance_patch_state

ATTACHED_DIFF_NAME = "__PATCH.diff"
APPLIED_DIFF_NAME = "__APPLIED.diff"


def _workspace_path(patch_id: str) -> Path:
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    return Path(txn["workspace_path"])


def _mark_failed_best_effort(patch_id: str, error: str) -> None:
    try:
        advance_patch_state(patch_id, "FAILED")
    except Exception:
        pass
    try:
        append_audit_event(patch_id, "DIFF_APPLY_FAILED", error=error)
    except Exception:
        pass


def apply_diff_file(patch_id: str, diff_file: Path) -> Path:
    workspace_path = _workspace_path(patch_id)
    if not workspace_path.exists():
        raise RuntimeError("Workspace does not exist. Reserve the patch first.")

    target = workspace_path / ATTACHED_DIFF_NAME
    shutil.copy2(diff_file, target)

    try:
        check_code, check_stdout, check_stderr = run_command(
            ["git", "apply", "--check", str(target)], workspace_path
        )
        if check_code != 0:
            raise RuntimeError("git apply --check failed:\n" + (check_stderr or check_stdout))

        apply_code, apply_stdout, apply_stderr = run_command(
            ["git", "apply", str(target)], workspace_path
        )
        if apply_code != 0:
            raise RuntimeError("git apply failed:\n" + (apply_stderr or apply_stdout))

        actual_diff = workspace_path / APPLIED_DIFF_NAME
        diff_code, diff_stdout, diff_stderr = run_command(
            ["git", "diff", "--binary", "HEAD"], workspace_path
        )
        if diff_code != 0:
            raise RuntimeError("git diff failed after apply:\n" + (diff_stderr or diff_stdout))
        actual_diff.write_text(diff_stdout, encoding="utf-8")

        stats_code, stats_stdout, stats_stderr = run_command(
            ["git", "diff", "--numstat", "HEAD"], workspace_path
        )
        if stats_code != 0:
            raise RuntimeError("git diff --numstat failed:\n" + (stats_stderr or stats_stdout))
        name_code, name_stdout, name_stderr = run_command(
            ["git", "diff", "--name-only", "HEAD"], workspace_path
        )
        if name_code != 0:
            raise RuntimeError("git diff --name-only failed:\n" + (name_stderr or name_stdout))

        pdir = store.patch_dir(patch_id)
        artifacts_dir = pdir / "artifacts" / "diffs"
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, artifacts_dir / target.name)
        shutil.copy2(actual_diff, artifacts_dir / actual_diff.name)

        txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
        txn["attached_diff_path"] = str(target)
        txn["applied_diff_path"] = str(actual_diff)
        txn["changed_files"] = [line.strip() for line in name_stdout.splitlines() if line.strip()]
        txn["numstat"] = stats_stdout.strip().splitlines()
        store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", txn)

        append_audit_event(
            patch_id,
            "DIFF_APPLIED",
            source_diff=str(diff_file),
            stored_as=str(target),
            applied_diff=str(actual_diff),
            changed_files=txn["changed_files"],
        )
        return actual_diff
    except RuntimeError as e:
        _mark_failed_best_effort(patch_id, str(e))
        raise


def attached_diff_path(patch_id: str) -> Path | None:
    workspace_path = _workspace_path(patch_id)
    target = workspace_path / ATTACHED_DIFF_NAME
    return target if target.exists() else None


def applied_diff_path(patch_id: str) -> Path | None:
    workspace_path = _workspace_path(patch_id)
    target = workspace_path / APPLIED_DIFF_NAME
    return target if target.exists() else None
