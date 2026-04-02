class PatchClawError(Exception):
    pass


class InvalidTransitionError(PatchClawError):
    pass


class ApprovalRequiredError(PatchClawError):
    pass


class ConstraintViolationError(PatchClawError):
    pass


class PatchConflictError(PatchClawError):
    pass


class VerificationFailedError(PatchClawError):
    pass
