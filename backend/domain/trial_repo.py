from uuid import UUID, uuid4

from core.errors import DomainError


def _session_key(session_id):
    # Job payloads carry the uuid as a string; normalise for uuid columns.
    return session_id if isinstance(session_id, UUID) else UUID(str(session_id))


def get_or_create_signature(conn, venue_class, panels, crew, crossing_m, hold_seconds):
    existing = conn.execute(
        """SELECT signature_id FROM trial_move_signatures
           WHERE venue_class = %s AND panels = %s AND crew = %s
             AND crossing_m = %s AND hold_seconds = %s""",
        (venue_class, panels, crew, crossing_m, hold_seconds),
    ).fetchone()
    if existing is not None:
        return existing["signature_id"]
    signature_id = "TS-" + uuid4().hex[:12].upper()
    conn.execute(
        """INSERT INTO trial_move_signatures
           (signature_id, venue_class, panels, crew, crossing_m, hold_seconds)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT DO NOTHING""",
        (signature_id, venue_class, panels, crew, crossing_m, hold_seconds),
    )
    # A concurrent transaction may have registered the same workload first.
    return conn.execute(
        """SELECT signature_id FROM trial_move_signatures
           WHERE venue_class = %s AND panels = %s AND crew = %s
             AND crossing_m = %s AND hold_seconds = %s""",
        (venue_class, panels, crew, crossing_m, hold_seconds),
    ).fetchone()["signature_id"]


def insert_session(conn, venue, venue_class, trial_date, slot_quota):
    session_id = uuid4()
    row = conn.execute(
        """INSERT INTO trial_sessions
           (session_id, venue, venue_class, trial_date, slot_quota, state)
           VALUES (%s, %s, %s, %s, %s, 'preparing')
           ON CONFLICT (venue, trial_date) DO NOTHING
           RETURNING *""",
        (session_id, venue, venue_class, trial_date, slot_quota),
    ).fetchone()
    if row is None:
        raise DomainError(409, "a trial session already exists for this venue and date")
    return row


def get_session(conn, session_id, *, lock=False):
    query = "SELECT * FROM trial_sessions WHERE session_id = %s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (_session_key(session_id),)).fetchone()
    if row is None:
        raise DomainError(404, "trial session not found")
    return row


def insert_move(conn, session_id, signature_id, cue):
    conn.execute(
        """INSERT INTO trial_moves
           (session_id, signature_id, show_code, cue_code, scene, panels, crew,
            crossing_m, hold_seconds)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (session_id, signature_id, show_code, cue_code) DO NOTHING""",
        (session_id, signature_id, cue["show_code"], cue["cue_code"], cue["scene"],
         cue["panels"], cue["crew"], cue["crossing_m"], cue["hold_seconds"]),
    )


def list_moves(conn, session_id):
    return conn.execute(
        "SELECT * FROM trial_moves WHERE session_id = %s",
        (session_id,),
    ).fetchall()


def update_estimate(conn, session_id, signature_id, estimate):
    conn.execute(
        """UPDATE trial_moves
           SET p50_seconds = %s, p90_seconds = %s, estimate_reason = %s
           WHERE session_id = %s AND signature_id = %s""",
        (estimate["p50_seconds"], estimate["p90_seconds"],
         estimate["estimate_reason"], session_id, signature_id),
    )


def mark_session_ready(conn, session_id):
    return conn.execute(
        "UPDATE trial_sessions SET state = 'ready' WHERE session_id = %s RETURNING *",
        (session_id,),
    ).fetchone()


def list_sessions(conn):
    return conn.execute(
        "SELECT * FROM trial_sessions ORDER BY trial_date DESC, created_at DESC LIMIT 50"
    ).fetchall()


def active_bookings(conn, session_id, *, lock=False):
    # Both booked and practiced appointments still occupy a trial slot.
    query = (
        "SELECT * FROM trial_bookings "
        "WHERE session_id = %s AND status IN ('booked', 'practiced') "
        "ORDER BY created_at, booking_id"
    )
    if lock:
        query += " FOR UPDATE"
    return conn.execute(query, (session_id,)).fetchall()


def find_active_booking_for_show(conn, session_id, show_code):
    return conn.execute(
        """SELECT * FROM trial_bookings
           WHERE session_id = %s AND show_code = %s AND status = 'booked'""",
        (session_id, show_code),
    ).fetchone()


def find_active_booking_for_signature(conn, session_id, signature_id):
    return conn.execute(
        """SELECT * FROM trial_bookings
           WHERE session_id = %s AND signature_id = %s AND status = 'booked'""",
        (session_id, signature_id),
    ).fetchone()


def insert_booking(conn, session_id, signature_id, show_code, shared_group):
    return conn.execute(
        """INSERT INTO trial_bookings
           (booking_id, session_id, signature_id, show_code, status, shared_group)
           VALUES (%s, %s, %s, %s, 'booked', %s)
           ON CONFLICT DO NOTHING RETURNING *""",
        (uuid4(), session_id, signature_id, show_code, shared_group),
    ).fetchone()


def get_booking(conn, booking_id, *, lock=False):
    query = "SELECT * FROM trial_bookings WHERE booking_id = %s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (booking_id,)).fetchone()
    if row is None:
        raise DomainError(404, "trial booking not found")
    return row


def cancel_booking(conn, booking_id):
    return conn.execute(
        """UPDATE trial_bookings SET status = 'cancelled', cancelled_at = now()
           WHERE booking_id = %s RETURNING *""",
        (booking_id,),
    ).fetchone()


def complete_booking(conn, booking_id, sample_code):
    return conn.execute(
        """UPDATE trial_bookings
           SET status = 'practiced', practiced_at = now(), practice_sample_code = %s
           WHERE booking_id = %s RETURNING *""",
        (sample_code, booking_id),
    ).fetchone()


def mark_practiced(conn, session_id, signature_id):
    conn.execute(
        "UPDATE trial_moves SET practiced = true WHERE session_id = %s AND signature_id = %s",
        (session_id, signature_id),
    )


def shared_show_codes(conn, session_id, signature_id):
    return [
        row["show_code"] for row in conn.execute(
            """SELECT DISTINCT show_code FROM trial_moves
               WHERE session_id = %s AND signature_id = %s ORDER BY show_code""",
            (session_id, signature_id),
        ).fetchall()
    ]
