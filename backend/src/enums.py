from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    READER = "reader"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Verdict(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class TrialState(StrEnum):
    OPEN = "open"
    DECIDED = "decided"


class PressGroup(StrEnum):
    CONTROL = "control"
    TREATMENT = "treatment"


class PressVersion(StrEnum):
    OLD = "old"
    NEW = "new"
