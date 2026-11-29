from uuid import uuid4

from core.errors import DomainError
from domain import trial_repo
from domain.timing_repo import insert_sample
from domain.trial_estimates import estimate_signature

# Booking states that still occupy a trial slot.
ACTIVE_STATES = ("booked", "practiced")


def _move_sort_key(move):
    # Unestimable moves lead; the rest fall by the P90-P50 gap, largest first.
    if move["p50_seconds"] is None:
        rank, gap = 0, 0
    else:
        rank = 1
        gap = move["p90_seconds"] - move["p50_seconds"]
    return (rank, -gap, move["show_code"], move["cue_code"])


def trial_queue(conn, session_id):
    """Unbooked moves in trial-list order for one session.

    A move leaves a show's list once that show holds or shares an active
    booking for its signature; the same signature stays available to other
    shows so they can join the shared appointment.
    """
    moves = trial_repo.list_moves(conn, session_id)
    booked_pairs = {
        (row["signature_id"], row["show_code"])
        for row in conn.execute(
            """SELECT DISTINCT signature_id, show_code FROM trial_bookings
               WHERE session_id = %s AND status = 'booked'""",
            (session_id,),
        ).fetchall()
    }
    pending = [
        move for move in moves
        if not move["practiced"] and (move["signature_id"], move["show_code"]) not in booked_pairs
    ]
    pending.sort(key=_move_sort_key)
    return pending


def session_detail(conn, session):
    session_id = session["session_id"]
    moves = trial_repo.list_moves(conn, session_id)
    bookings = conn.execute(
        "SELECT * FROM trial_bookings WHERE session_id = %s ORDER BY created_at, booking_id",
        (session_id,),
    ).fetchall()
    active = [row for row in bookings if row["status"] in ACTIVE_STATES]
    return {
        **session,
        "slots_used": len({row["shared_group"] for row in active}),
        "queue": [_queue_entry(move) for move in trial_queue(conn, session_id)],
        "moves": [_move_entry(move) for move in sorted(moves, key=_move_sort_key)],
        "bookings": bookings,
    }


def _queue_entry(move):
    return {
        "show_code": move["show_code"],
        "cue_code": move["cue_code"],
        "scene": move["scene"],
        "signature_id": move["signature_id"],
        "panels": move["panels"],
        "crew": move["crew"],
        "crossing_m": move["crossing_m"],
        "hold_seconds": move["hold_seconds"],
        "p50_seconds": move["p50_seconds"],
        "p90_seconds": move["p90_seconds"],
        "p90_minus_p50": (
            None if move["p50_seconds"] is None
            else move["p90_seconds"] - move["p50_seconds"]
        ),
        "estimable": move["p50_seconds"] is not None,
        "estimate_reason": move["estimate_reason"],
    }


def _move_entry(move):
    return {**_queue_entry(move), "practiced": move["practiced"]}


def claim_booking(conn, session_id, show_code):
    """Take the front unbooked move of this show's list; back off when full.

    Locking the session serialises two simultaneous submissions so neither
    double-counts a shared appointment; the partial unique indexes are the
    backstop against duplicate or same-signature double placement.
    """
    session = trial_repo.get_session(conn, session_id, lock=True)
    if session["state"] != "ready":
        raise DomainError(409, "trial estimates are not ready yet")

    existing = trial_repo.find_active_booking_for_show(conn, session_id, show_code)
    if existing is not None:
        # Retries must not occupy another slot: the same request gets its booking.
        return {"booking": existing, "shared": False, "reused": True}

    show_moves = [
        move for move in trial_queue(conn, session_id)
        if move["show_code"] == show_code
    ]
    if not show_moves:
        raise DomainError(409, "no unbooked move remains for this show")
    target = show_moves[0]

    shared = trial_repo.find_active_booking_for_signature(
        conn, session_id, target["signature_id"]
    )
    if shared is not None:
        # Same day, same venue, identical workload: join the existing appointment.
        row = trial_repo.insert_booking(
            conn, session_id, target["signature_id"], show_code, shared["shared_group"]
        )
        if row is None:
            raise DomainError(409, "the move was booked concurrently; retry for the next one")
        return {"booking": row, "shared": True, "reused": False}

    used = len({
        row["shared_group"]
        for row in trial_repo.active_bookings(conn, session_id)
        if row["status"] in ACTIVE_STATES
    })
    if used >= session["slot_quota"]:
        # Quota full: the submission is returned without holding any slot.
        raise DomainError(409, "trial quota is full; the submission was returned without a slot")

    row = trial_repo.insert_booking(
        conn, session_id, target["signature_id"], show_code, uuid4()
    )
    if row is None:
        raise DomainError(409, "the move was booked concurrently; retry for the next one")
    return {"booking": row, "shared": False, "reused": False}


def cancel_booking(conn, session_id, booking_id, reason):
    booking = trial_repo.get_booking(conn, booking_id, lock=True)
    if booking["session_id"] != session_id:
        raise DomainError(404, "trial booking not found in this session")
    if booking["status"] != "booked":
        raise DomainError(409, "only an unpractised booking can be cancelled to free a slot")
    cancelled = trial_repo.cancel_booking(conn, booking_id)
    return {"booking": cancelled, "reason": reason, "slot_freed": True}


def complete_practice(conn, session_id, booking_id, payload):
    booking = trial_repo.get_booking(conn, booking_id, lock=True)
    if booking["session_id"] != session_id:
        raise DomainError(404, "trial booking not found in this session")
    if booking["status"] != "booked":
        raise DomainError(409, "this booking has already been closed")

    session = trial_repo.get_session(conn, session_id, lock=True)
    signature = conn.execute(
        "SELECT * FROM trial_move_signatures WHERE signature_id = %s",
        (booking["signature_id"],),
    ).fetchone()

    sample = {
        "sample_code": payload.sample_code,
        "rehearsal_ref": payload.rehearsal_ref,
        "venue_class": session["venue_class"],
        "measured_on": payload.measured_on,
        "panels": signature["panels"],
        "crew": signature["crew"],
        "crossing_m": signature["crossing_m"],
        "hold_seconds": signature["hold_seconds"],
        "elapsed_seconds": payload.elapsed_seconds,
    }
    if sample["elapsed_seconds"] <= sample["hold_seconds"]:
        raise DomainError(409, "elapsed time must include both the technical hold and movement")
    insert_sample(conn, sample)

    updated = trial_repo.complete_booking(conn, booking_id, payload.sample_code)
    # Every show sharing the appointment is done with this move.
    trial_repo.mark_practiced(conn, session_id, booking["signature_id"])
    conn.execute(
        """UPDATE trial_bookings SET status = 'practiced', practiced_at = now(),
             practice_sample_code = %s
           WHERE session_id = %s AND signature_id = %s AND status = 'booked'""",
        (payload.sample_code, session_id, booking["signature_id"]),
    )

    # New timing lands: re-estimate every still-unbooked move and re-rank.
    reestimate_open_moves(conn, session)
    refreshed = trial_repo.get_session(conn, session_id)
    return {
        "booking": updated,
        "practiced_shows": trial_repo.shared_show_codes(
            conn, session_id, booking["signature_id"]
        ),
        "queue": [_queue_entry(move) for move in trial_queue(conn, session_id)],
        "slots_used": len({
            row["shared_group"]
            for row in trial_repo.active_bookings(conn, session_id)
            if row["status"] in ACTIVE_STATES
        }),
        "session_state": refreshed["state"],
    }


def reestimate_open_moves(conn, session):
    """Re-fit unbooked moves from current same-venue timing history."""
    history = conn.execute(
        "SELECT * FROM changeover_samples WHERE venue_class = %s "
        "ORDER BY measured_on DESC, sample_code DESC LIMIT 400",
        (session["venue_class"],),
    ).fetchall()
    booked_pairs = {
        (row["signature_id"], row["show_code"])
        for row in conn.execute(
            "SELECT DISTINCT signature_id, show_code FROM trial_bookings "
            "WHERE session_id = %s AND status = 'booked'",
            (session["session_id"],),
        ).fetchall()
    }
    for move in trial_repo.list_moves(conn, session["session_id"]):
        if move["practiced"] or (move["signature_id"], move["show_code"]) in booked_pairs:
            continue
        estimate = estimate_signature(move, history)
        trial_repo.update_estimate(conn, session["session_id"], move["signature_id"], estimate)
