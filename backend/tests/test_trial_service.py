"""Service orchestration tests with an in-memory fake repository.

The real PostgreSQL row locks and partial indexes are exercised in deployment;
here the session-lock semantics are emulated so quota, sharing, retry and
re-ranking rules can be verified deterministically.
"""
from dataclasses import dataclass, field
from uuid import uuid4

import pytest

from core.errors import DomainError
from domain import trial_repo
from domain import trial_service


@dataclass
class FakeSession:
    session_id: str = "S1"
    venue_class: str = "blackbox"
    slot_quota: int = 2
    state: str = "ready"

    def __getitem__(self, key):
        return getattr(self, key)


@dataclass
class FakeBooking:
    booking_id: str
    session_id: str
    signature_id: str
    show_code: str
    status: str = "booked"
    shared_group: str = field(default_factory=lambda: str(uuid4()))
    practice_sample_code: str | None = None

    def __getitem__(self, key):
        return getattr(self, key)


def make_move(signature_id, show_code, cue_code, p50, p90, *, practiced=False):
    return {
        "session_id": "S1",
        "signature_id": signature_id,
        "show_code": show_code,
        "cue_code": cue_code,
        "scene": cue_code.title(),
        "panels": 4, "crew": 3, "crossing_m": 10, "hold_seconds": 2,
        "p50_seconds": p50,
        "p90_seconds": p90,
        "estimate_reason": None if p50 is not None else "only 0 same-workload timings; 6 required",
        "practiced": practiced,
    }


class FakeRepo:
    def __init__(self, session, moves):
        self.session = session
        self.moves = list(moves)
        self.bookings: list[FakeBooking] = []
        self.samples = []
        self.updated_estimates = []
        self.inserted_sample = None

    # session / moves
    def get_session(self, conn, session_id, *, lock=False):
        assert session_id == self.session.session_id
        return self.session

    def list_moves(self, conn, session_id):
        return list(self.moves)

    def update_estimate(self, conn, session_id, signature_id, estimate):
        self.updated_estimates.append((signature_id, estimate))
        for move in self.moves:
            if move["signature_id"] == signature_id:
                move["p50_seconds"] = estimate["p50_seconds"]
                move["p90_seconds"] = estimate["p90_seconds"]
                move["estimate_reason"] = estimate["estimate_reason"]

    def mark_practiced(self, conn, session_id, signature_id):
        for move in self.moves:
            if move["signature_id"] == signature_id:
                move["practiced"] = True

    def shared_show_codes(self, conn, session_id, signature_id):
        return sorted({
            move["show_code"] for move in self.moves
            if move["signature_id"] == signature_id
        })

    # bookings
    def active_bookings(self, conn, session_id, *, lock=False):
        return [b for b in self.bookings if b.status in ("booked", "practiced")]

    def find_active_booking_for_show(self, conn, session_id, show_code):
        return next(
            (b for b in self.bookings
             if b.session_id == session_id and b.show_code == show_code and b.status == "booked"),
            None,
        )

    def find_active_booking_for_signature(self, conn, session_id, signature_id):
        return next(
            (b for b in self.bookings
             if b.session_id == session_id and b.signature_id == signature_id
             and b.status == "booked"),
            None,
        )

    def insert_booking(self, conn, session_id, signature_id, show_code, shared_group):
        if self.find_active_booking_for_show(conn, session_id, show_code) is not None:
            return None
        booking = FakeBooking(
            booking_id=str(uuid4()), session_id=session_id,
            signature_id=signature_id, show_code=show_code, shared_group=shared_group,
        )
        self.bookings.append(booking)
        return {
            "booking_id": booking.booking_id, "session_id": booking.session_id,
            "signature_id": booking.signature_id, "show_code": booking.show_code,
            "status": booking.status, "shared_group": booking.shared_group,
        }

    def get_booking(self, conn, booking_id, *, lock=False):
        booking = next((b for b in self.bookings if b.booking_id == booking_id), None)
        if booking is None:
            raise DomainError(404, "trial booking not found")
        return booking

    def cancel_booking(self, conn, booking_id):
        booking = self.get_booking(conn, booking_id)
        booking.status = "cancelled"
        return {"booking_id": booking.booking_id, "status": booking.status}

    def complete_booking(self, conn, booking_id, sample_code):
        booking = self.get_booking(conn, booking_id)
        booking.status = "practiced"
        booking.practice_sample_code = sample_code
        return {"booking_id": booking.booking_id, "status": booking.status,
                "practice_sample_code": sample_code}


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)


class _One:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class FakeConn:
    """Supports only the raw SQL statements issued by trial_service."""

    def __init__(self, repo):
        self.repo = repo

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        if "SELECT DISTINCT signature_id, show_code FROM trial_bookings" in text:
            session_id = params[0]
            return _Rows([
                {"signature_id": b.signature_id, "show_code": b.show_code}
                for b in self.repo.bookings
                if b.session_id == session_id and b.status == "booked"
            ])
        if text.startswith("SELECT * FROM trial_move_signatures"):
            signature_id = params[0]
            move = next(m for m in self.repo.moves if m["signature_id"] == signature_id)
            return _One({
                "panels": move["panels"], "crew": move["crew"],
                "crossing_m": move["crossing_m"], "hold_seconds": move["hold_seconds"],
            })
        if text.startswith("SELECT * FROM changeover_samples"):
            return _Rows(self.repo.samples)
        if text.startswith("UPDATE trial_bookings SET status = 'practiced'"):
            sample_code, session_id, signature_id = params
            for booking in self.repo.bookings:
                if (booking.session_id == session_id
                        and booking.signature_id == signature_id
                        and booking.status == "booked"):
                    booking.status = "practiced"
                    booking.practice_sample_code = sample_code
            return _One(None)
        raise AssertionError(f"unexpected SQL: {text}")


@pytest.fixture
def harness(monkeypatch):
    session = FakeSession()
    moves = [
        make_move("SIG-U", "SHOW-A", "CUE-U", None, None),
        make_move("SIG-X", "SHOW-A", "CUE-X", 20, 60),   # gap 40
        make_move("SIG-Y", "SHOW-B", "CUE-Y", 20, 50),   # gap 30
        make_move("SIG-Z", "SHOW-C", "CUE-Z", 20, 40),   # gap 20
    ]
    repo = FakeRepo(session, moves)
    conn = FakeConn(repo)

    for name in [
        "get_session", "list_moves", "update_estimate", "mark_practiced",
        "shared_show_codes", "active_bookings", "find_active_booking_for_show",
        "find_active_booking_for_signature", "insert_booking", "get_booking",
        "cancel_booking", "complete_booking",
    ]:
        monkeypatch.setattr(trial_repo, name, getattr(repo, name))

    monkeypatch.setattr(trial_service, "insert_sample",
                        lambda c, sample: repo.samples.append(sample) or sample)
    monkeypatch.setattr(
        trial_service, "estimate_signature",
        lambda move, history: {
            "p50_seconds": 11, "p90_seconds": 18, "estimate_reason": None,
        },
    )
    return repo, conn


def test_queue_orders_unestimable_first_then_by_gap(harness):
    repo, conn = harness
    queue = trial_service.trial_queue(conn, "S1")
    assert [entry["signature_id"] for entry in queue] == ["SIG-U", "SIG-X", "SIG-Y", "SIG-Z"]
    assert queue[0]["p50_seconds"] is None
    assert queue[1]["p90_seconds"] - queue[1]["p50_seconds"] == 40


def test_claims_take_front_move_and_fill_quota_then_return(harness):
    repo, conn = harness
    first = trial_service.claim_booking(conn, "S1", "SHOW-A")
    assert first["booking"]["signature_id"] == "SIG-U"
    assert first["shared"] is False and first["reused"] is False

    second = trial_service.claim_booking(conn, "S1", "SHOW-B")
    assert second["booking"]["signature_id"] == "SIG-Y"

    # Quota is 2 and both appointments are taken: the third show is returned.
    with pytest.raises(DomainError) as exc:
        trial_service.claim_booking(conn, "S1", "SHOW-C")
    assert exc.value.status == 409
    assert "quota is full" in exc.value.detail
    assert repo.find_active_booking_for_show(conn, "S1", "SHOW-C") is None


def test_retry_returns_same_booking_without_occupying_another_slot(harness):
    repo, conn = harness
    first = trial_service.claim_booking(conn, "S1", "SHOW-A")
    again = trial_service.claim_booking(conn, "S1", "SHOW-A")
    assert again["reused"] is True
    assert again["booking"]["booking_id"] == first["booking"]["booking_id"]
    assert len(repo.bookings) == 1


def test_cancelling_unpractised_booking_frees_the_slot(harness):
    repo, conn = harness
    booking = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    result = trial_service.cancel_booking(conn, "S1", booking["booking_id"], "road blocked")
    assert result["slot_freed"] is True

    retried = trial_service.claim_booking(conn, "S1", "SHOW-A")
    # The freed unpractised move returns to the front of the list.
    assert retried["booking"]["signature_id"] == "SIG-U"


def test_cancel_only_allowed_before_practice(harness):
    repo, conn = harness
    booking = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    repo.get_booking(conn, booking["booking_id"]).status = "practiced"
    with pytest.raises(DomainError) as exc:
        trial_service.cancel_booking(conn, "S1", booking["booking_id"], "late")
    assert exc.value.status == 409


def test_identical_workload_shares_one_appointment_and_quota(harness):
    repo, conn = harness
    # SHOW-B's front move becomes the same workload as SHOW-A's front move.
    for move in repo.moves:
        if move["show_code"] == "SHOW-B" and move["cue_code"] == "CUE-Y":
            move["signature_id"] = "SIG-U"
            move["p50_seconds"] = None
            move["p90_seconds"] = None
            move["estimate_reason"] = "only 0 same-workload timings; 6 required"

    first = trial_service.claim_booking(conn, "S1", "SHOW-A")
    shared = trial_service.claim_booking(conn, "S1", "SHOW-B")
    assert shared["shared"] is True
    assert shared["booking"]["shared_group"] == first["booking"]["shared_group"]
    assert shared["booking"]["booking_id"] != first["booking"]["booking_id"]

    # One shared appointment uses one of the two slots, so SHOW-C still fits.
    third = trial_service.claim_booking(conn, "S1", "SHOW-C")
    assert third["booking"]["signature_id"] == "SIG-Z"


class _Payload:
    def __init__(self, **data):
        self.__dict__.update(data)


def test_practice_marks_every_sharing_show_done_and_reestimates_open_moves(harness):
    repo, conn = harness
    # Two shows share one signature appointment.
    for move in repo.moves:
        if move["show_code"] == "SHOW-B" and move["cue_code"] == "CUE-Y":
            move["signature_id"] = "SIG-U"
            move["p50_seconds"] = None
            move["p90_seconds"] = None
            move["estimate_reason"] = "only 0 same-workload timings; 6 required"

    booking_a = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    shared = trial_service.claim_booking(conn, "S1", "SHOW-B")
    assert shared["shared"] is True

    payload = _Payload(
        sample_code="TRIAL-01", rehearsal_ref="江堤试换",
        measured_on="2026-11-29", elapsed_seconds=58,
    )
    result = trial_service.complete_practice(conn, "S1", booking_a["booking_id"], payload)

    assert result["practiced_shows"] == ["SHOW-A", "SHOW-B"]
    assert all(
        b.status == "practiced" and b.practice_sample_code == "TRIAL-01"
        for b in repo.bookings if b.signature_id == "SIG-U"
    )
    assert all(m["practiced"] for m in repo.moves if m["signature_id"] == "SIG-U")
    assert repo.samples[-1]["sample_code"] == "TRIAL-01"
    assert repo.samples[-1]["panels"] == 4

    # Unbooked moves were re-estimated with the new timing and the list re-ranked.
    reestimated_signatures = {sig for sig, _ in repo.updated_estimates}
    assert "SIG-X" in reestimated_signatures and "SIG-Z" in reestimated_signatures
    assert "SIG-U" not in reestimated_signatures
    queue_signatures = [entry["signature_id"] for entry in result["queue"]]
    assert "SIG-U" not in queue_signatures


def test_practised_appointment_keeps_occupying_its_slot(harness):
    repo, conn = harness
    booking = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    trial_service.claim_booking(conn, "S1", "SHOW-B")  # fills quota 2
    payload = _Payload(
        sample_code="TRIAL-02", rehearsal_ref="江堤试换",
        measured_on="2026-11-29", elapsed_seconds=44,
    )
    result = trial_service.complete_practice(conn, "S1", booking["booking_id"], payload)
    # Practising finishes the move but does not return the appointment's slot.
    assert result["slots_used"] == 2
    with pytest.raises(DomainError) as exc:
        trial_service.claim_booking(conn, "S1", "SHOW-C")
    assert "quota is full" in exc.value.detail


def test_practice_rejects_elapsed_not_covering_hold(harness):
    repo, conn = harness
    booking = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    payload = _Payload(
        sample_code="TRIAL-BAD", rehearsal_ref="江堤试换",
        measured_on="2026-11-29", elapsed_seconds=2,
    )
    with pytest.raises(DomainError) as exc:
        trial_service.complete_practice(conn, "S1", booking["booking_id"], payload)
    assert exc.value.status == 409
    assert repo.samples == []


def test_cancel_rejects_booking_from_another_session(harness):
    repo, conn = harness
    booking = trial_service.claim_booking(conn, "S1", "SHOW-A")["booking"]
    with pytest.raises(DomainError) as exc:
        trial_service.cancel_booking(conn, "OTHER", booking["booking_id"], "cross-session")
    assert exc.value.status == 404
    assert repo.get_booking(conn, booking["booking_id"]).status == "booked"


def test_claim_blocked_until_estimates_are_ready(harness):
    repo, conn = harness
    repo.session.state = "preparing"
    with pytest.raises(DomainError) as exc:
        trial_service.claim_booking(conn, "S1", "SHOW-A")
    assert "not ready" in exc.value.detail
