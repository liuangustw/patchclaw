from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.execution.apply_patch import apply_diff_file
from app.providers.base import GenerationOptions, ProviderConfigurationError, ProviderResponseError
from app.providers.factory import get_provider

MAX_FILE_CHARS = 20000

BuilderConfigurationError = ProviderConfigurationError
BuilderGenerationError = ProviderResponseError


def _workspace_path(patch_id: str) -> Path:
    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    return Path(txn["workspace_path"])


def _read_allowed_files(workspace_path: Path, allowed_paths: list[str]) -> list[dict[str, str]]:
    files: list[dict[str, str]] = []
    for rel in allowed_paths:
        path = workspace_path / rel
        if not path.exists() or not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        files.append({"path": rel, "content": content[:MAX_FILE_CHARS]})
    return files


def build_generation_payload(patch_id: str, extra_instructions: str = "") -> dict[str, Any]:
    req = store.read_patch_json(patch_id, "PATCH_REQUEST.json")
    pdir = store.patch_dir(patch_id)
    draft = store.read_patch_json(patch_id, "PATCH_SPEC_DRAFT.json") if (pdir / "PATCH_SPEC_DRAFT.json").exists() else None
    approved = store.read_patch_json(patch_id, "PATCH_SPEC_APPROVED.json")
    plan = store.read_patch_json(patch_id, "PATCH_PLAN.json") if (pdir / "PATCH_PLAN.json").exists() else None
    workspace_path = _workspace_path(patch_id)
    files = _read_allowed_files(workspace_path, approved["constraints"]["allowed_paths"])
    return {
        "patch_id": patch_id,
        "request": req,
        "draft": draft,
        "approved": approved,
        "plan": plan,
        "workspace_path": str(workspace_path),
        "allowed_files": files,
        "extra_instructions": extra_instructions.strip(),
    }


def _build_prompts(payload: dict[str, Any]) -> tuple[str, str]:
    system = (
        "You are PatchClaw Builder. Produce exactly one unified git diff that edits only the approved paths. "
        "Do not explain. Do not include markdown prose outside the diff. "
        "Never edit forbidden paths. Keep the patch minimal. "
        "If tests are mentioned, make the code changes needed to satisfy them. "
        "Return only a unified diff. A fenced ```diff block is acceptable, but no commentary is allowed."
    )
    user = {
        "task": "Generate a minimal unified diff for this approved patch.",
        "rules": [
            "Only modify files inside approved.constraints.allowed_paths",
            "Respect max_files_changed, max_lines_added, and max_lines_deleted",
            "Do not create new files unless explicitly allowed",
            "If no valid patch can be produced, return an empty diff fence",
        ],
        "payload": payload,
    }
    return system, json.dumps(user, ensure_ascii=False, indent=2)


def _extract_diff(text: str) -> str:
    fenced = re.findall(r"```diff\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[0].strip() + "\n"
    if "diff --git" in text or text.startswith("--- "):
        return text.strip() + "\n"
    raise BuilderGenerationError("Model did not return a diff block")


def generate_and_apply_diff(patch_id: str, extra_instructions: str = "") -> dict[str, Any]:
    payload = build_generation_payload(patch_id, extra_instructions=extra_instructions)
    pdir = store.patch_dir(patch_id)
    artifacts_dir = pdir / "artifacts" / "builder"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    store.write_patch_json(patch_id, "BUILD_REQUEST.json", payload)

    system_prompt, user_prompt = _build_prompts(payload)
    provider = get_provider()
    raw_response = provider.generate_text(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        options=GenerationOptions(temperature=0.1, max_output_tokens=4096),
    )
    (artifacts_dir / "BUILD_RESPONSE.txt").write_text(raw_response, encoding="utf-8")

    diff_text = _extract_diff(raw_response)
    generated_diff_path = artifacts_dir / "GENERATED.diff"
    generated_diff_path.write_text(diff_text, encoding="utf-8")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".diff") as tmp:
        tmp.write(diff_text.encode("utf-8"))
        temp_path = Path(tmp.name)
    try:
        apply_diff_file(patch_id, temp_path)
    finally:
        temp_path.unlink(missing_ok=True)

    txn = store.read_patch_json(patch_id, "PATCH_TRANSACTION.json")
    txn["generated_diff_path"] = str(generated_diff_path)
    txn["builder_mode"] = "llm"
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", txn)

    append_audit_event(
        patch_id,
        "DIFF_GENERATED",
        generated_diff_path=str(generated_diff_path),
        changed_files=txn.get("changed_files", []),
    )
    return {
        "patch_id": patch_id,
        "generated_diff_path": str(generated_diff_path),
        "changed_files": txn.get("changed_files", []),
    }
