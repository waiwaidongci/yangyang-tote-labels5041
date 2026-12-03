from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = "id, name, checksum, box_count, state, fallback, created_at, decided_at"


def insert_trial(conn, name, checksum, assignment, actor_id):
    created = conn.execute(
        f"INSERT INTO press_trials(id,name,checksum,box_count,created_by) VALUES (%s,%s,%s,%s,%s) "
        f"ON CONFLICT(name) DO NOTHING RETURNING {SUMMARY}",
        (uuid4(), name, checksum, len(assignment), actor_id),
    ).fetchone()
    if created is None:
        return conn.execute(f"SELECT {SUMMARY} FROM press_trials WHERE name=%s", (name,)).fetchone(), False
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO press_trial_boxes(trial_id,box_id,grp) VALUES (%s,%s,%s)",
            [(created["id"], box_id, str(grp)) for box_id, grp in sorted(assignment.items())],
        )
    return created, True


def retrieve(conn, trial_id, lock=False):
    statement = f"SELECT {SUMMARY} FROM press_trials WHERE id=%s"
    if lock:
        statement += " FOR UPDATE"
    return conn.execute(statement, (trial_id,)).fetchone()


def latest(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM press_trials ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def box(conn, trial_id, box_id):
    return conn.execute(
        "SELECT * FROM press_trial_boxes WHERE trial_id=%s AND box_id=%s", (trial_id, box_id),
    ).fetchone()


def boxes(conn, trial_id):
    return conn.execute(
        "SELECT * FROM press_trial_boxes WHERE trial_id=%s ORDER BY box_id", (trial_id,),
    ).fetchall()


def boxes_page(conn, trial_id, limit, offset):
    return conn.execute(
        "SELECT * FROM press_trial_boxes WHERE trial_id=%s ORDER BY box_id LIMIT %s OFFSET %s",
        (trial_id, limit, offset),
    ).fetchall()


def confirm(conn, trial_id, box_id, version):
    return conn.execute(
        """UPDATE press_trial_boxes SET accepted_version=%s, accepted_at=now()
        WHERE trial_id=%s AND box_id=%s AND accepted_version IS NULL RETURNING *""",
        (version, trial_id, box_id),
    ).fetchone()


def record_scan(conn, trial_id, box_id, ok):
    return conn.execute(
        """UPDATE press_trial_boxes SET first_scan_ok=%s, first_scan_at=now()
        WHERE trial_id=%s AND box_id=%s AND first_scan_at IS NULL RETURNING *""",
        (ok, trial_id, box_id),
    ).fetchone()


def record_receipt(conn, trial_id, box_id, reprint):
    return conn.execute(
        """UPDATE press_trial_boxes SET reprint=%s, receipt_at=now()
        WHERE trial_id=%s AND box_id=%s AND receipt_at IS NULL RETURNING *""",
        (reprint, trial_id, box_id),
    ).fetchone()


def trigger_fallback(conn, trial_id):
    return conn.execute(
        f"UPDATE press_trials SET fallback=true WHERE id=%s AND state='open' AND NOT fallback RETURNING {SUMMARY}",
        (trial_id,),
    ).fetchone()


def pending_takeover(conn, trial_id):
    return conn.execute(
        "SELECT count(*) AS n FROM press_trial_boxes "
        "WHERE trial_id=%s AND grp='treatment' AND accepted_version IS NULL",
        (trial_id,),
    ).fetchone()["n"]


def insert_decision(conn, trial_id, actor_id, promote, note, basis):
    conn.execute(
        "INSERT INTO press_trial_decisions(trial_id,decided_by,promote,note,basis) VALUES (%s,%s,%s,%s,%s)",
        (trial_id, actor_id, promote, note, Jsonb(basis)),
    )
    conn.execute("UPDATE press_trials SET state='decided', decided_at=now() WHERE id=%s", (trial_id,))


def decision(conn, trial_id):
    return conn.execute(
        """SELECT d.trial_id, d.promote, d.note, d.basis, d.created_at, u.username AS decided_by
        FROM press_trial_decisions d JOIN users u ON u.id=d.decided_by WHERE d.trial_id=%s""",
        (trial_id,),
    ).fetchone()
