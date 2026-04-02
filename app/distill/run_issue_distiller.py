from __future__ import annotations

import json

import app.storage.json_store as store
from app.audit.append_audit_event import append_audit_event
from app.orchestrator.lifecycle import advance_patch_state
from app.providers.base import GenerationOptions, ProviderError
from app.providers.factory import get_provider


def _fallback_draft(patch_id: str, req: dict) -> dict:
    return {
        "patch_id": patch_id,
        "problem_statement": req["feedback_summary"],
        "intended_outcome": f"Resolve bug: {req['title']}",
        "candidate_paths": [],
        "risk_notes": [
            "Candidate paths are empty until human review narrows scope.",
            "LLM distillation unavailable or failed; this draft was produced by fallback mode.",
        ],
    }


def _build_prompts(req: dict) -> tuple[str, str]:
    system = (
        "You are PatchClaw Distiller. Convert the bug report into a compact JSON object only. "
        "Do not include markdown or explanation. Return valid JSON with these keys exactly: "
        "problem_statement, intended_outcome, candidate_paths, risk_notes. "
        "candidate_paths must be an array of likely file paths or module hints. "
        "risk_notes must be an array of short strings."
    )
    user = {
        "title": req["title"],
        "feedback_summary": req["feedback_summary"],
        "repo": req["repo"],
    }
    return system, json.dumps(user, ensure_ascii=False, indent=2)


def _extract_json_object(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.replace("json\n", "", 1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in provider response")
    return json.loads(text[start:end + 1])


def run_issue_distiller(patch_id: str) -> dict:
    advance_patch_state(patch_id, "DISTILLING")
    req = store.read_patch_json(patch_id, "PATCH_REQUEST.json")

    try:
        provider = get_provider()
        system_prompt, user_prompt = _build_prompts(req)
        raw = provider.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            options=GenerationOptions(temperature=0.1, max_output_tokens=1200),
        )
        distilled = _extract_json_object(raw)
        draft = {
            "patch_id": patch_id,
            "problem_statement": distilled.get("problem_statement", req["feedback_summary"]),
            "intended_outcome": distilled.get("intended_outcome", f"Resolve bug: {req['title']}"),
            "candidate_paths": distilled.get("candidate_paths", []),
            "risk_notes": distilled.get("risk_notes", []),
        }
    except (ProviderError, ValueError, json.JSONDecodeError):
        draft = _fallback_draft(patch_id, req)

    store.write_patch_json(patch_id, "PATCH_SPEC_DRAFT.json", draft)
    advance_patch_state(patch_id, "DRAFT_READY")
    advance_patch_state(patch_id, "AWAITING_HUMAN_APPROVAL")
    append_audit_event(patch_id, "DRAFT_SPEC_CREATED")
    return draft
