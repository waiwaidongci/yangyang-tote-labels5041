"""随机分班、原组归因指标与接班门槛，供印房新版模型试验使用。"""
from src.enums import PressGroup, PressVersion


MIN_BOXES = 4
MAX_BOXES = 5000
ASSIGNED_VERSION = {PressGroup.CONTROL: PressVersion.OLD, PressGroup.TREATMENT: PressVersion.NEW}
RULE = {
    "receipts": "complete",
    "reprint_rate": "treatment < control",
    "first_scan_fail_rate": "treatment <= control",
}


def assign(box_ids, rnd):
    """Split boxes into two balanced groups with a uniform random shuffle."""
    shuffled = list(box_ids)
    rnd.shuffle(shuffled)
    half = (len(shuffled) + 1) // 2
    assignment = {box: PressGroup.CONTROL for box in shuffled[:half]}
    assignment.update({box: PressGroup.TREATMENT for box in shuffled[half:]})
    return assignment


def _rate(part, whole):
    return None if whole == 0 else round(part / whole, 6)


def group_metrics(boxes):
    """Attribute every record to the original group, including re-judged boxes."""
    receipts = [box for box in boxes if box["receipt_at"] is not None]
    scans = [box for box in boxes if box["first_scan_at"] is not None]
    reprints = sum(1 for box in receipts if box["reprint"])
    failures = sum(1 for box in scans if not box["first_scan_ok"])
    return {
        "boxes": len(boxes),
        "confirmed": sum(1 for box in boxes if box["accepted_version"] is not None),
        "rejudged": sum(
            1 for box in boxes
            if box["accepted_version"] is not None and box["accepted_version"] != ASSIGNED_VERSION[box["grp"]]
        ),
        "receipts": len(receipts),
        "reprints": reprints,
        "reprint_rate": _rate(reprints, len(receipts)),
        "first_scans": len(scans),
        "first_scan_fails": failures,
        "first_scan_fail_rate": _rate(failures, len(scans)),
    }


def evaluate(boxes):
    """The new version may take over only with complete receipts, a strictly
    lower reprint rate, and no rise in the first-scan failure rate."""
    groups = {
        group: group_metrics([box for box in boxes if box["grp"] == group])
        for group in (PressGroup.CONTROL, PressGroup.TREATMENT)
    }
    control, treatment = groups[PressGroup.CONTROL], groups[PressGroup.TREATMENT]
    complete = len(boxes) > 0 and all(box["receipt_at"] is not None for box in boxes)
    rates = (
        control["reprint_rate"], treatment["reprint_rate"],
        control["first_scan_fail_rate"], treatment["first_scan_fail_rate"],
    )
    eligible = (
        complete
        and all(rate is not None for rate in rates)
        and treatment["reprint_rate"] < control["reprint_rate"]
        and treatment["first_scan_fail_rate"] <= control["first_scan_fail_rate"]
    )
    return {"rule": RULE, "groups": groups, "receipts_complete": complete, "eligible": eligible}


def box_view(box):
    assigned = ASSIGNED_VERSION[box["grp"]]
    return {
        "box_id": box["box_id"],
        "group": box["grp"],
        "assigned_version": assigned,
        "accepted_version": box["accepted_version"],
        "rejudged": box["accepted_version"] is not None and box["accepted_version"] != assigned,
        "accepted_at": box["accepted_at"],
        "first_scan_ok": box["first_scan_ok"],
        "first_scan_at": box["first_scan_at"],
        "reprint": box["reprint"],
        "receipt_at": box["receipt_at"],
    }
