from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.domain import press_trial
from src.enums import PressGroup, PressVersion, TrialState


BoxId = Annotated[str, Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")]


class TrialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=3, max_length=120, pattern=r"^[^/\\]+$")
    boxes: list[BoxId] = Field(min_length=press_trial.MIN_BOXES, max_length=press_trial.MAX_BOXES)


class TrialItem(BaseModel):
    id: UUID
    name: str
    checksum: str
    box_count: int
    state: TrialState
    fallback: bool
    created_at: datetime
    decided_at: datetime | None


class GroupMetrics(BaseModel):
    boxes: int
    confirmed: int
    rejudged: int
    receipts: int
    reprints: int
    reprint_rate: float | None
    first_scans: int
    first_scan_fails: int
    first_scan_fail_rate: float | None


class TrialDetail(TrialItem):
    groups: dict[PressGroup, GroupMetrics]


class BoxItem(BaseModel):
    box_id: str
    group: PressGroup
    assigned_version: PressVersion
    accepted_version: PressVersion | None
    rejudged: bool
    accepted_at: datetime | None
    first_scan_ok: bool | None
    first_scan_at: datetime | None
    reprint: bool | None
    receipt_at: datetime | None


class ConfirmationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    box_id: BoxId
    version: PressVersion


class ConfirmationItem(BoxItem):
    effective: bool


class FirstScanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    box_id: BoxId
    ok: bool


class ReceiptInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    box_id: BoxId
    reprint: bool


class EventItem(BoxItem):
    recorded: bool


class Evaluation(BaseModel):
    trial_id: UUID
    state: TrialState
    rule: dict[str, str]
    groups: dict[PressGroup, GroupMetrics]
    receipts_complete: bool
    eligible: bool


class DecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    promote: bool
    note: str = Field(min_length=8, max_length=600)


class DecisionItem(BaseModel):
    trial_id: UUID
    promote: bool
    note: str
    basis: dict[str, Any]
    decided_by: str
    created_at: datetime
