from __future__ import annotations

from app.domain.enums import PatchState

ALLOWED_TRANSITIONS = {
    PatchState.RECEIVED.value: {PatchState.DISTILLING.value},
    PatchState.DISTILLING.value: {PatchState.DRAFT_READY.value, PatchState.FAILED.value},
    PatchState.DRAFT_READY.value: {PatchState.AWAITING_HUMAN_APPROVAL.value},
    PatchState.AWAITING_HUMAN_APPROVAL.value: {PatchState.APPROVED.value, PatchState.CANCELLED.value},
    PatchState.APPROVED.value: {PatchState.PLANNING.value},
    PatchState.PLANNING.value: {PatchState.QUEUED.value, PatchState.CONFLICTED.value, PatchState.FAILED.value},
    PatchState.QUEUED.value: {PatchState.RESERVED.value, PatchState.CANCELLED.value},
    PatchState.RESERVED.value: {PatchState.EXECUTING.value, PatchState.ROLLED_BACK.value, PatchState.CONFLICTED.value, PatchState.FAILED.value},
    PatchState.EXECUTING.value: {PatchState.VERIFYING.value, PatchState.ROLLED_BACK.value, PatchState.FAILED.value},
    PatchState.VERIFYING.value: {PatchState.FINALIZING.value, PatchState.ROLLED_BACK.value, PatchState.ESCALATED.value, PatchState.FAILED.value},
    PatchState.FINALIZING.value: {PatchState.COMPLETED.value},
    PatchState.FAILED.value: {PatchState.ROLLED_BACK.value, PatchState.ESCALATED.value},
    PatchState.CONFLICTED.value: {PatchState.QUEUED.value, PatchState.ESCALATED.value, PatchState.CANCELLED.value, PatchState.ROLLED_BACK.value},
    PatchState.COMPLETED.value: set(),
    PatchState.ROLLED_BACK.value: set(),
    PatchState.ESCALATED.value: set(),
    PatchState.CANCELLED.value: set(),
}
