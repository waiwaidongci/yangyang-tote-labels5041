import hashlib
import json
import secrets

from src.database import pool
from src.domain import press_trial
from src.enums import PressGroup, PressVersion, TrialState
from src.errors import Problem
from src.models import audit, trials


def create(data, actor_id):
    if len(set(data.boxes)) != len(data.boxes):
        raise Problem(422, "duplicate_boxes", "Box IDs must be unique within a trial.")
    checksum = hashlib.sha256(
        json.dumps(sorted(data.boxes), separators=(",", ":")).encode(),
    ).hexdigest()
    assignment = press_trial.assign(data.boxes, secrets.SystemRandom())
    with pool.connection() as conn:
        item, created = trials.insert_trial(conn, data.name, checksum, assignment, actor_id)
        if item["checksum"] != checksum:
            raise Problem(409, "trial_name_conflict", "That name already identifies a different set of boxes.")
        if created:
            audit.record(conn, actor_id, "press_trial.created", item["id"], {"boxes": item["box_count"]})
    return item


def list_trials(limit, offset):
    with pool.connection() as conn:
        return trials.latest(conn, limit, offset)


def detail(trial_id):
    with pool.connection() as conn:
        trial = trials.retrieve(conn, trial_id)
        if trial is None:
            raise Problem(404, "trial_missing", "Press trial was not found.")
        boxes = trials.boxes(conn, trial_id)
    return {**trial, "groups": press_trial.evaluate(boxes)["groups"]}


def boxes(trial_id, limit, offset):
    with pool.connection() as conn:
        if trials.retrieve(conn, trial_id) is None:
            raise Problem(404, "trial_missing", "Press trial was not found.")
        rows = trials.boxes_page(conn, trial_id, limit, offset)
    return [press_trial.box_view(row) for row in rows]


def _trial_and_box(conn, trial_id, box_id):
    trial = trials.retrieve(conn, trial_id)
    if trial is None:
        raise Problem(404, "trial_missing", "Press trial was not found.")
    box = trials.box(conn, trial_id, box_id)
    if box is None:
        raise Problem(404, "box_missing", "The box is not part of this trial.")
    return trial, box


def confirm(trial_id, data):
    """The print shop's first confirmation wins; retries never reprint."""
    version = data.version.value
    with pool.connection() as conn:
        trial, box = _trial_and_box(conn, trial_id, data.box_id)
        if box["accepted_version"] is None:
            if trial["state"] != TrialState.OPEN:
                raise Problem(409, "trial_decided", "The trial already has a final decision.")
            assigned = press_trial.ASSIGNED_VERSION[box["grp"]]
            takeover = box["grp"] == PressGroup.TREATMENT and version == PressVersion.OLD and trial["fallback"]
            if version != assigned and not takeover:
                raise Problem(409, "version_not_allowed", "The old version may only take over stalled new-version boxes after fallback.")
            updated = trials.confirm(conn, trial_id, data.box_id, version)
            if updated is not None:
                return {**press_trial.box_view(updated), "effective": True}
            box = trials.box(conn, trial_id, data.box_id)
        return {**press_trial.box_view(box), "effective": False}


def fallback(trial_id, actor_id):
    """The old version takes over unconfirmed boxes; accepted orders proceed."""
    with pool.connection() as conn:
        trial = trials.retrieve(conn, trial_id)
        if trial is None:
            raise Problem(404, "trial_missing", "Press trial was not found.")
        if trial["state"] != TrialState.OPEN:
            raise Problem(409, "trial_decided", "The trial already has a final decision.")
        updated = trials.trigger_fallback(conn, trial_id)
        if updated is not None:
            trial = updated
            audit.record(conn, actor_id, "press_trial.fallback", trial_id, {"takeover_boxes": trials.pending_takeover(conn, trial_id)})
        boxes = trials.boxes(conn, trial_id)
    return {**trial, "groups": press_trial.evaluate(boxes)["groups"]}


def first_scan(trial_id, data):
    """Late first-scan records still attribute to the original group."""
    with pool.connection() as conn:
        trial, box = _trial_and_box(conn, trial_id, data.box_id)
        if box["first_scan_at"] is None:
            if trial["state"] != TrialState.OPEN:
                raise Problem(409, "trial_decided", "The trial already has a final decision.")
            if box["accepted_version"] is None:
                raise Problem(409, "not_confirmed", "The box has no confirmed print order yet.")
            updated = trials.record_scan(conn, trial_id, data.box_id, data.ok)
            if updated is not None:
                return {**press_trial.box_view(updated), "recorded": True}
            box = trials.box(conn, trial_id, data.box_id)
        if box["first_scan_ok"] != data.ok:
            raise Problem(409, "first_scan_conflict", "A different first-scan result is already recorded.")
        return {**press_trial.box_view(box), "recorded": False}


def receipt(trial_id, data):
    """Completion receipts attribute to the original group, even when re-judged."""
    with pool.connection() as conn:
        trial, box = _trial_and_box(conn, trial_id, data.box_id)
        if box["receipt_at"] is None:
            if trial["state"] != TrialState.OPEN:
                raise Problem(409, "trial_decided", "The trial already has a final decision.")
            if box["accepted_version"] is None:
                raise Problem(409, "not_confirmed", "The box has no confirmed print order yet.")
            updated = trials.record_receipt(conn, trial_id, data.box_id, data.reprint)
            if updated is not None:
                return {**press_trial.box_view(updated), "recorded": True}
            box = trials.box(conn, trial_id, data.box_id)
        if box["reprint"] != data.reprint:
            raise Problem(409, "receipt_conflict", "A different reprint outcome is already recorded.")
        return {**press_trial.box_view(box), "recorded": False}


def evaluation(trial_id):
    with pool.connection() as conn:
        trial = trials.retrieve(conn, trial_id)
        if trial is None:
            raise Problem(404, "trial_missing", "Press trial was not found.")
        boxes = trials.boxes(conn, trial_id)
    return {"trial_id": trial["id"], "state": trial["state"], **press_trial.evaluate(boxes)}


def decide(trial_id, actor_id, data):
    with pool.connection() as conn:
        trial = trials.retrieve(conn, trial_id, lock=True)
        if trial is None:
            raise Problem(404, "trial_missing", "Press trial was not found.")
        existing = trials.decision(conn, trial_id)
        if existing is not None:
            if existing["promote"] == data.promote and existing["note"] == data.note:
                return existing
            raise Problem(409, "trial_decided", "This trial already has a final decision.")
        outcome = press_trial.evaluate(trials.boxes(conn, trial_id))
        if not outcome["receipts_complete"]:
            raise Problem(409, "receipts_incomplete", "Completion receipts are still missing for some boxes.")
        if data.promote and not outcome["eligible"]:
            raise Problem(409, "promotion_blocked", "Takeover requires a lower reprint rate and no rise in first-scan failures.")
        trials.insert_decision(conn, trial_id, actor_id, data.promote, data.note, outcome)
        audit.record(conn, actor_id, "press_trial.decided", trial_id, {"promote": data.promote})
        return trials.decision(conn, trial_id)


def read_decision(trial_id):
    with pool.connection() as conn:
        item = trials.decision(conn, trial_id)
    if item is None:
        raise Problem(404, "decision_missing", "The trial has no final decision.")
    return item
