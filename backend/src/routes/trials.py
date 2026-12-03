from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.cache import write_allowed
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.trials import (
    BoxItem,
    ConfirmationInput,
    ConfirmationItem,
    DecisionInput,
    DecisionItem,
    Evaluation,
    EventItem,
    FirstScanInput,
    ReceiptInput,
    TrialDetail,
    TrialInput,
    TrialItem,
)
from src.services import trials


router = APIRouter(prefix="/press-trials", tags=["Press trials"])


def event_quota(user):
    if not write_allowed(f"press_event:{user['id']}", 240):
        raise Problem(429, "event_limited", "Box event quota reached.")


@router.post("", response_model=TrialItem, status_code=201)
def create(data: TrialInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"press_trial:{user['id']}", 12):
        raise Problem(429, "trial_limited", "Press trial quota reached.")
    return trials.create(data, user["id"])


@router.get("", response_model=list[TrialItem])
def list_trials(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return trials.list_trials(limit, offset)


@router.get("/{trial_id}", response_model=TrialDetail)
def detail(trial_id: UUID, _user=Depends(current_user)):
    return trials.detail(trial_id)


@router.get("/{trial_id}/boxes", response_model=list[BoxItem])
def list_boxes(
    trial_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return trials.boxes(trial_id, limit, offset)


@router.post("/{trial_id}/confirmations", response_model=ConfirmationItem)
def confirm(trial_id: UUID, data: ConfirmationInput, user=Depends(require(Role.ANALYST))):
    event_quota(user)
    return trials.confirm(trial_id, data)


@router.post("/{trial_id}/fallback", response_model=TrialDetail)
def fallback(trial_id: UUID, user=Depends(require(Role.ANALYST))):
    return trials.fallback(trial_id, user["id"])


@router.post("/{trial_id}/first-scans", response_model=EventItem)
def first_scan(trial_id: UUID, data: FirstScanInput, user=Depends(require(Role.ANALYST))):
    event_quota(user)
    return trials.first_scan(trial_id, data)


@router.post("/{trial_id}/receipts", response_model=EventItem)
def receipt(trial_id: UUID, data: ReceiptInput, user=Depends(require(Role.ANALYST))):
    event_quota(user)
    return trials.receipt(trial_id, data)


@router.get("/{trial_id}/evaluation", response_model=Evaluation)
def evaluation(trial_id: UUID, _user=Depends(current_user)):
    return trials.evaluation(trial_id)


@router.put("/{trial_id}/decision", response_model=DecisionItem)
def decide(trial_id: UUID, data: DecisionInput, user=Depends(require(Role.REVIEWER))):
    return trials.decide(trial_id, user["id"], data)


@router.get("/{trial_id}/decision", response_model=DecisionItem)
def read_decision(trial_id: UUID, _user=Depends(current_user)):
    return trials.read_decision(trial_id)
