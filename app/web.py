from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from urllib.parse import quote_plus

from app.approval.record_review_decision import approve_patch
from app.builder.generate_diff import BuilderConfigurationError, BuilderGenerationError, generate_and_apply_diff
from app.distill.run_issue_distiller import run_issue_distiller
from app.domain.errors import ApprovalRequiredError, ConstraintViolationError, InvalidTransitionError, PatchConflictError, PatchClawError, VerificationFailedError
from app.execution.apply_patch import apply_diff_file, applied_diff_path, attached_diff_path
from app.execution.finalize import finalize_patch
from app.execution.rollback import rollback_patch
from app.intake.create_patch_request import create_patch_request
from app.planning.build_patch_plan import build_patch_plan
from app.queue.scheduler import enqueue_patch, reserve_patch
from app.storage.json_store import patch_dir, read_patch_json, state_root
from app.verify.run_verify import run_verification

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = Jinja2Templates(directory=str(ROOT / "app" / "templates"))

app = FastAPI(title="PatchClaw UI")
app.mount("/static", StaticFiles(directory=str(ROOT / "app" / "static")), name="static")

ARTIFACT_FILES = [
    "PATCH_REQUEST.json",
    "PATCH_STATE.json",
    "PATCH_SPEC_DRAFT.json",
    "REVIEW_DECISION.json",
    "PATCH_SPEC_APPROVED.json",
    "PATCH_PLAN.json",
    "PATCH_TRANSACTION.json",
    "BUILD_REQUEST.json",
    "PATCH_RESULT.json",
]


def _list_patch_ids() -> list[str]:
    base = state_root() / "patches" / "by_patch_id"
    if not base.exists():
        return []
    return sorted([p.name for p in base.iterdir() if p.is_dir()], reverse=True)


def _load_patch_summary(patch_id: str) -> dict[str, Any] | None:
    """Return summary dict, or None if the patch directory is incomplete/corrupt."""
    pdir = patch_dir(patch_id)
    try:
        request = json.loads((pdir / "PATCH_REQUEST.json").read_text(encoding="utf-8"))
        state = json.loads((pdir / "PATCH_STATE.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return {
        "patch_id": patch_id,
        "title": request.get("title", "(untitled)"),
        "summary": request.get("feedback_summary", ""),
        "priority": request.get("priority", 50),
        "current_state": state.get("current_state", "unknown"),
        "updated_at": state.get("timestamps", {}).get("updated_at", ""),
    }


def _pretty(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _split_lines(text: str) -> list[str]:
    return [line.strip() for line in text.replace(",", "\n").splitlines() if line.strip()]


def _encode_msg(msg: str) -> str:
    """URL-encode a flash message so it never leaks internal details via raw exception text."""
    return quote_plus(msg)


def _redirect_to_patch(patch_id: str, message: str) -> RedirectResponse:
    return RedirectResponse(url=f"/patches/{patch_id}?message={_encode_msg(message)}", status_code=303)


def _user_message_for_error(prefix: str, exc: Exception) -> str:
    if isinstance(exc, (ConstraintViolationError, InvalidTransitionError, ApprovalRequiredError, VerificationFailedError, PatchConflictError)):
        return f"{prefix}: {exc}"
    return f"{prefix}: an unexpected error occurred — check server logs"


# Maps current state → which action buttons are enabled in the UI.
_STATE_ACTIONS: dict[str, set[str]] = {
    "RECEIVED":               {"distill"},
    "DISTILLING":             set(),
    "DRAFT_READY":            {"approve"},
    "AWAITING_HUMAN_APPROVAL": {"approve"},
    "APPROVED":               {"plan"},
    "PLANNING":               set(),
    "QUEUED":                 {"reserve", "rollback"},
    "RESERVED":               {"generate_diff", "upload_diff", "rollback"},
    "EXECUTING":              {"generate_diff", "upload_diff", "verify", "rollback"},
    "VERIFYING":              {"verify", "finalize", "rollback"},
    "FINALIZING":             {"finalize"},
    "COMPLETED":              set(),
    "FAILED":                 {"rollback"},
    "ROLLED_BACK":            set(),
    "ESCALATED":              set(),
    "CANCELLED":              set(),
    "CONFLICTED":             {"enqueue", "rollback"},
}


def _verification_card(patch_id: str) -> dict[str, Any] | None:
    pdir = patch_dir(patch_id)
    result_path = pdir / "PATCH_RESULT.json"
    if not result_path.exists():
        return None
    result = json.loads(result_path.read_text(encoding="utf-8"))
    verification = result.get("verification", {})
    tests = verification.get("tests", {})
    scope = verification.get("scope", {})
    return {
        "status": verification.get("status", "unknown"),
        "summary": result.get("summary", ""),
        "failed_stage": verification.get("failed_stage"),
        "findings": verification.get("findings", []),
        "tests_status": tests.get("status", "unknown"),
        "test_results": tests.get("results", []),
        "changed_files": scope.get("changed_files", []),
        "scope_stats": scope.get("stats", {}),
    }


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    summaries = [_load_patch_summary(pid) for pid in _list_patch_ids()]
    patches = [s for s in summaries if s is not None]
    return TEMPLATES.TemplateResponse(
        request,
        "index.html",
        {
            "patches": patches,
            "message": request.query_params.get("message", ""),
        },
    )


@app.post("/patches", response_class=HTMLResponse)
def create_patch(
    title: str = Form(...),
    summary: str = Form(...),
    repo: str = Form("."),
    priority: int = Form(50),
):
    patch_id = create_patch_request(title=title.strip(), summary=summary.strip(), repo=repo.strip() or ".", priority=priority)
    return RedirectResponse(url=f"/patches/{patch_id}?message=Patch+created", status_code=303)


@app.get("/patches/{patch_id}", response_class=HTMLResponse)
def patch_detail(request: Request, patch_id: str):
    pdir = patch_dir(patch_id)
    if not pdir.exists():
        return RedirectResponse(url="/?message=Patch+not+found", status_code=303)
    artifacts: list[dict[str, str]] = []
    for name in ARTIFACT_FILES:
        path = pdir / name
        if path.exists():
            artifacts.append({"name": name, "pretty": _pretty(json.loads(path.read_text(encoding="utf-8")))})
    state = read_patch_json(patch_id, "PATCH_STATE.json")
    request_json = read_patch_json(patch_id, "PATCH_REQUEST.json")
    draft = None
    approved = None
    diff_path = None
    applied_path = None
    generated_path = None
    txn = None
    if (pdir / "PATCH_SPEC_DRAFT.json").exists():
        draft = read_patch_json(patch_id, "PATCH_SPEC_DRAFT.json")
    if (pdir / "PATCH_SPEC_APPROVED.json").exists():
        approved = read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    if (pdir / "PATCH_TRANSACTION.json").exists():
        txn = read_patch_json(patch_id, "PATCH_TRANSACTION.json")
        attached = attached_diff_path(patch_id)
        if attached:
            diff_path = str(attached)
        applied = applied_diff_path(patch_id)
        if applied:
            applied_path = str(applied)
        generated_path = txn.get("generated_diff_path")
    verification_card = _verification_card(patch_id)
    current_state = state.get("current_state", "RECEIVED")
    allowed_actions = _STATE_ACTIONS.get(current_state, set())
    return TEMPLATES.TemplateResponse(
        request,
        "patch_detail.html",
        {
            "patch_id": patch_id,
            "request_json": request_json,
            "state": state,
            "draft": draft,
            "approved": approved,
            "txn": txn,
            "diff_path": diff_path,
            "applied_path": applied_path,
            "generated_path": generated_path,
            "verification_card": verification_card,
            "artifacts": artifacts,
            "message": request.query_params.get("message", ""),
            "allowed_actions": allowed_actions,
        },
    )


@app.post("/patches/{patch_id}/distill")
def distill_patch(patch_id: str):
    try:
        run_issue_distiller(patch_id)
        message = "Draft JSON created"
    except Exception as exc:
        message = _user_message_for_error("Distill failed", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/approve")
def approve_patch_route(
    patch_id: str,
    allowed_paths: str = Form(""),
    required_tests: str = Form(""),
    forbidden_paths: str = Form(".github/workflows/\ninfra/"),
    max_files_changed: int = Form(5),
    max_lines_added: int = Form(200),
    max_lines_deleted: int = Form(200),
    notes: str = Form(""),
):
    try:
        approve_patch(
            patch_id=patch_id,
            allowed_paths=_split_lines(allowed_paths),
            required_tests=_split_lines(required_tests),
            forbidden_paths=_split_lines(forbidden_paths),
            max_files_changed=max_files_changed,
            max_lines_added=max_lines_added,
            max_lines_deleted=max_lines_deleted,
            notes=notes,
        )
        message = "Approved JSON created"
    except Exception as exc:
        message = _user_message_for_error("Approve failed", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/plan")
def plan_patch(patch_id: str):
    try:
        build_patch_plan(patch_id)
        message = "Plan created"
    except Exception as exc:
        message = _user_message_for_error("Plan failed", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/enqueue")
def enqueue_patch_route(patch_id: str):
    try:
        enqueue_patch(patch_id)
        message = "Patch enqueued"
    except Exception as exc:
        message = _user_message_for_error("Enqueue failed", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/reserve")
def reserve_patch_route(patch_id: str):
    try:
        repo_root = Path(read_patch_json(patch_id, "PATCH_REQUEST.json")["repo"]).resolve()
        reserve_patch(patch_id, repo_root)
        message = "Patch reserved successfully"
    except PatchConflictError:
        message = "Reserve failed: patch conflicts with an active lock"
    except Exception:
        message = "Reserve failed: an unexpected error occurred — check server logs"
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/upload-diff")
async def upload_diff_route(patch_id: str, diff_file: UploadFile = File(...)):
    suffix = Path(diff_file.filename or "patch.diff").suffix or ".diff"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await diff_file.read()
        tmp.write(content)
        temp_path = Path(tmp.name)
    try:
        stored = apply_diff_file(patch_id, temp_path)
        message = _encode_msg(f"Diff uploaded: {stored.name}")
    except Exception:
        message = _encode_msg("Diff upload failed — check server logs for details")
    finally:
        temp_path.unlink(missing_ok=True)
    return RedirectResponse(url=f"/patches/{patch_id}?message={message}", status_code=303)


@app.post("/patches/{patch_id}/generate-diff")
def generate_diff_route(
    patch_id: str,
    extra_instructions: str = Form(""),
):
    try:
        result = generate_and_apply_diff(patch_id, extra_instructions=extra_instructions)
        changed = len(result.get("changed_files", []))
        message = _encode_msg(f"Generated and applied diff ({changed} files)")
    except BuilderConfigurationError:
        message = _encode_msg("Diff generation failed: provider not configured — check your API key env vars")
    except BuilderGenerationError:
        message = _encode_msg("Diff generation failed: model did not return a valid diff")
    except Exception:
        message = _encode_msg("Diff generation failed — check server logs")
    return RedirectResponse(url=f"/patches/{patch_id}?message={message}", status_code=303)


@app.post("/patches/{patch_id}/verify")
def verify_patch_route(patch_id: str):
    try:
        run_verification(patch_id)
        message = "Verification finished"
    except Exception as exc:
        message = _user_message_for_error("Verification failed", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/finalize")
def finalize_patch_route(patch_id: str):
    try:
        finalize_patch(patch_id)
        message = "Patch finalized"
    except Exception as exc:
        message = _user_message_for_error("Finalize blocked", exc)
    return _redirect_to_patch(patch_id, message)


@app.post("/patches/{patch_id}/rollback")
def rollback_patch_route(patch_id: str):
    try:
        rollback_patch(patch_id)
        message = "Patch rolled back"
    except Exception as exc:
        message = _user_message_for_error("Rollback failed", exc)
    return _redirect_to_patch(patch_id, message)
