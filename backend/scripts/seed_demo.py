"""Create the three local accounts, deterministic observations, and a demo press trial once."""
import hashlib
import json
import random
from uuid import uuid4

from src.config import settings
from src.database import pool
from src.domain import press_trial
from src.domain.contract import SAMPLE_FILE
from src.domain.fixture import sample_rows
from src.enums import PressGroup, Role
from src.models import datasets, users
from src.schemas.datasets import DatasetInput
from src.security import password_digest
from src.services.datasets import prepare


TRIAL_NAME = "press-run-Z17"


def seed_trial(conn, actor_id):
    ids = [f"tote-z17-{i:03d}" for i in range(1, 41)]
    checksum = hashlib.sha256(json.dumps(sorted(ids), separators=(",", ":")).encode()).hexdigest()
    created = conn.execute(
        "INSERT INTO press_trials(id,name,checksum,box_count,fallback,created_by) "
        "VALUES (%s,%s,%s,%s,true,%s) ON CONFLICT(name) DO NOTHING RETURNING id",
        (uuid4(), TRIAL_NAME, checksum, len(ids), actor_id),
    ).fetchone()
    if created is None:
        return
    assignment = press_trial.assign(ids, random.Random(916))
    treatment = sorted(box for box, grp in assignment.items() if grp == PressGroup.TREATMENT)
    control = sorted(box for box, grp in assignment.items() if grp == PressGroup.CONTROL)
    takeover = set(treatment[:3])
    scan_failures = {control[1], control[4], treatment[2]}
    reprints = set(control[:5]) | set(treatment[5:8])
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO press_trial_boxes(
                trial_id, box_id, grp, accepted_version, accepted_at,
                first_scan_ok, first_scan_at, reprint, receipt_at)
            VALUES (%s,%s,%s,%s,now(),%s,now(),%s,now())""",
            [
                (
                    created["id"], box_id, str(assignment[box_id]),
                    "old" if assignment[box_id] == PressGroup.CONTROL or box_id in takeover else "new",
                    box_id not in scan_failures, box_id in reprints,
                )
                for box_id in ids
            ],
        )


def seed():
    if len(settings.demo_password) < 12:
        raise RuntimeError("Set DEMO_PASSWORD before seeding.")
    rows, checksum = prepare(DatasetInput(name=SAMPLE_FILE, rows=sample_rows()))
    with pool.connection() as conn:
        for role in Role:
            if users.by_username(conn, role.value) is None:
                users.insert(conn, role.value, role.value, password_digest(settings.demo_password))
        datasets.insert(conn, SAMPLE_FILE, checksum, rows, None)
        seed_trial(conn, users.by_username(conn, Role.ANALYST.value)["id"])
        return conn.execute(
            "SELECT (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM datasets) AS datasets, "
            "(SELECT count(*) FROM press_trials) AS press_trials"
        ).fetchone()


if __name__ == "__main__":
    pool.open(wait=True)
    try:
        print(json.dumps(seed()))
    finally:
        pool.close()
