from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer
from rich import print

from app.approval.record_review_decision import approve_patch
from app.builder.generate_diff import generate_and_apply_diff
from app.distill.run_issue_distiller import run_issue_distiller
from app.execution.apply_patch import apply_diff_file
from app.execution.cleanup import cleanup_patch
from app.execution.finalize import finalize_patch
from app.execution.rollback import rollback_patch
from app.intake.create_patch_request import create_patch_request
from app.planning.build_patch_plan import build_patch_plan
from app.project.refresh_baseline import refresh_project_baseline
from app.queue.scheduler import enqueue_patch, run_once
from app.storage.json_store import patch_dir, read_patch_json
from app.verify.run_verify import run_verification

app = typer.Typer(help="PatchClaw CLI")
intake_app = typer.Typer(help="Create patch requests")
distill_app = typer.Typer(help="Distill bug reports")
review_app = typer.Typer(help="Approve patch specs")
plan_app = typer.Typer(help="Plan approved patches")
queue_app = typer.Typer(help="Queue and reserve patches")
project_app = typer.Typer(help="Project baseline commands")
patch_app = typer.Typer(help="Patch operations")
builder_app = typer.Typer(help="Generate diffs from approved patch specs")
verify_app = typer.Typer(help="Verification commands")

app.add_typer(intake_app, name="intake")
app.add_typer(distill_app, name="distill")
app.add_typer(review_app, name="review")
app.add_typer(plan_app, name="plan")
app.add_typer(queue_app, name="queue")
app.add_typer(project_app, name="project")
app.add_typer(patch_app, name="patch")
app.add_typer(builder_app, name="builder")
app.add_typer(verify_app, name="verify")


@project_app.command("refresh")
def project_refresh(repo_root: str = ".") -> None:
    refresh_project_baseline(Path(repo_root).resolve())
    print("[green]Project baseline refreshed[/green]")


@intake_app.command("feedback")
def intake_feedback(
    title: str = typer.Option(..., "--title"),
    summary: str = typer.Option(..., "--summary"),
    repo: str = typer.Option(".", "--repo"),
    priority: int = typer.Option(50, "--priority"),
) -> None:
    patch_id = create_patch_request(title=title, summary=summary, repo=repo, priority=priority)
    print({"patch_id": patch_id})


@distill_app.command("run")
def distill_run(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    data = run_issue_distiller(patch_id)
    print(data)


@review_app.command("approve")
def review_approve(
    patch_id: str = typer.Option(..., "--patch-id"),
    allowed_path: List[str] = typer.Option([], "--allowed-path"),
    required_test: List[str] = typer.Option([], "--required-test"),
    forbidden_path: List[str] = typer.Option([], "--forbidden-path"),
    max_files_changed: int = typer.Option(5, "--max-files-changed"),
    max_lines_added: int = typer.Option(200, "--max-lines-added"),
    max_lines_deleted: int = typer.Option(200, "--max-lines-deleted"),
    notes: str = typer.Option("", "--notes"),
) -> None:
    approve_patch(
        patch_id=patch_id,
        allowed_paths=allowed_path,
        required_tests=required_test,
        forbidden_paths=forbidden_path or None,
        max_files_changed=max_files_changed,
        max_lines_added=max_lines_added,
        max_lines_deleted=max_lines_deleted,
        notes=notes,
    )
    print({"patch_id": patch_id, "status": "approved"})


@plan_app.command("build")
def plan_build(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    data = build_patch_plan(patch_id)
    print(data)


@queue_app.command("enqueue")
def queue_enqueue(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    enqueue_patch(patch_id)
    print({"patch_id": patch_id, "status": "queued"})


@queue_app.command("run-once")
def queue_run_once(repo_root: str = ".") -> None:
    patch_id = run_once(Path(repo_root).resolve())
    print({"reserved_patch_id": patch_id})


@patch_app.command("inspect")
def patch_inspect(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    pdir = patch_dir(patch_id)
    output = {"patch_id": patch_id, "directory": str(pdir)}
    for name in [
        "PATCH_REQUEST.json",
        "PATCH_STATE.json",
        "PATCH_SPEC_DRAFT.json",
        "REVIEW_DECISION.json",
        "PATCH_SPEC_APPROVED.json",
        "PATCH_PLAN.json",
        "PATCH_TRANSACTION.json",
        "PATCH_RESULT.json",
    ]:
        path = pdir / name
        if path.exists():
            output[name] = json.loads(path.read_text(encoding="utf-8"))
    print(output)


@patch_app.command("apply-diff")
def patch_apply_diff(
    patch_id: str = typer.Option(..., "--patch-id"),
    diff_file: str = typer.Option(..., "--diff-file"),
) -> None:
    apply_diff_file(patch_id, Path(diff_file).resolve())
    print({"patch_id": patch_id, "diff_attached": diff_file})


@builder_app.command("generate-diff")
def builder_generate_diff(
    patch_id: str = typer.Option(..., "--patch-id"),
    extra_instructions: str = typer.Option("", "--extra-instructions"),
) -> None:
    data = generate_and_apply_diff(patch_id, extra_instructions=extra_instructions)
    print(data)


@verify_app.command("run")
def verify_run(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    data = run_verification(patch_id)
    print(data)


@patch_app.command("finalize")
def patch_finalize(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    finalize_patch(patch_id)
    print({"patch_id": patch_id, "status": "completed"})


@patch_app.command("rollback")
def patch_rollback(patch_id: str = typer.Option(..., "--patch-id")) -> None:
    rollback_patch(patch_id)
    print({"patch_id": patch_id, "status": "rolled_back"})


@patch_app.command("cleanup")
def patch_cleanup(
    patch_id: str = typer.Option(..., "--patch-id"),
    remove_snapshot: bool = typer.Option(False, "--remove-snapshot"),
) -> None:
    data = cleanup_patch(patch_id, remove_snapshot=remove_snapshot)
    print(data)


if __name__ == "__main__":
    app()
