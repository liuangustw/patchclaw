from enum import Enum


class PatchState(str, Enum):
    RECEIVED = "RECEIVED"
    DISTILLING = "DISTILLING"
    DRAFT_READY = "DRAFT_READY"
    AWAITING_HUMAN_APPROVAL = "AWAITING_HUMAN_APPROVAL"
    APPROVED = "APPROVED"
    PLANNING = "PLANNING"
    QUEUED = "QUEUED"
    RESERVED = "RESERVED"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    FINALIZING = "FINALIZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"
    ESCALATED = "ESCALATED"
    CANCELLED = "CANCELLED"
    CONFLICTED = "CONFLICTED"


class VerificationStage(str, Enum):
    SCOPE = "scope_checks"
    TEST = "test_checks"


class ResultStatus(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    ESCALATED = "escalated"
