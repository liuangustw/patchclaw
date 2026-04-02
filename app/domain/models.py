from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class PatchStateRecord(BaseModel):
    patch_id: str
    current_state: str
    previous_state: Optional[str] = None
    allowed_next_states: list[str]
    lock_status: str = "unlocked"
    owner: Optional[str] = None
    attempt: int = 0
    timestamps: dict[str, str]


class PatchRequest(BaseModel):
    patch_id: str
    repo: str
    title: str
    feedback_summary: str
    source_refs: list[str] = Field(default_factory=list)
    priority: int = 50
    created_at: str


class PatchSpecDraft(BaseModel):
    patch_id: str
    problem_statement: str
    intended_outcome: str
    candidate_paths: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)


class PatchSpecApproved(BaseModel):
    patch_id: str
    problem_statement: str
    intended_outcome: str
    constraints: dict[str, Any]
    acceptance_criteria: list[str]
    approved_at: str


class PatchPlan(BaseModel):
    patch_id: str
    planned_steps: list[str]
    expected_paths: list[str]
    verification_plan: dict[str, list[str]]


class PatchTransaction(BaseModel):
    patch_id: str
    workspace_path: str
    snapshot_path: Optional[str] = None
    snapshot_id: str
    branch_name: str
    started_at: str
    ended_at: Optional[str] = None
    base_commit: Optional[str] = None
    result_commit: Optional[str] = None
    attached_diff_path: Optional[str] = None
    applied_diff_path: Optional[str] = None
    generated_diff_path: Optional[str] = None
    builder_mode: Optional[str] = None
    changed_files: list[str] = Field(default_factory=list)
    numstat: list[str] = Field(default_factory=list)


class PatchResult(BaseModel):
    patch_id: str
    status: str
    summary: str
    verification: dict[str, Any]
    completed_at: str
