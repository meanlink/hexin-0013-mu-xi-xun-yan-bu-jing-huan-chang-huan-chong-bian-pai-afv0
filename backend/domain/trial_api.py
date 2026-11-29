from uuid import UUID

from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue
from domain.cue_order import current_cues
from domain.show_repo import fetch_performance
from domain.tasks import PREPARE_TRIAL_SESSION
from domain.trial_inputs import (
    CancelTrialBooking,
    CompleteTrialPractice,
    OpenTrialSession,
    SubmitTrialBooking,
)
from domain import trial_repo
from domain.trial_service import (
    cancel_booking,
    claim_booking,
    complete_practice,
    session_detail,
)

router = APIRouter(prefix="/trial-sessions", tags=["试换预约"])


@router.get("", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def list_trial_sessions():
    with transaction() as conn:
        return {"sessions": trial_repo.list_sessions(conn)}


@router.post("", dependencies=[Depends(allow("admin", "operator"))], status_code=202)
def open_trial_session(payload: OpenTrialSession):
    with transaction() as conn:
        session = trial_repo.insert_session(
            conn, payload.venue, payload.venue_class.value,
            payload.trial_date, payload.slot_quota,
        )
        seen = set()
        for show_code in payload.show_codes:
            show = fetch_performance(conn, show_code)
            if show["venue_class"] != payload.venue_class.value:
                raise DomainError(
                    409, f"performance {show_code} does not belong to venue class {payload.venue_class.value}"
                )
            for cue in current_cues(conn, show_code):
                signature_id = trial_repo.get_or_create_signature(
                    conn, payload.venue_class.value, cue["panels"], cue["crew"],
                    cue["crossing_m"], cue["hold_seconds"],
                )
                key = (signature_id, show_code)
                if key in seen:
                    continue
                seen.add(key)
                trial_repo.insert_move(conn, session["session_id"], signature_id, {
                    "show_code": show_code,
                    "cue_code": cue["cue_code"],
                    "scene": cue["scene"],
                    "panels": cue["panels"],
                    "crew": cue["crew"],
                    "crossing_m": cue["crossing_m"],
                    "hold_seconds": cue["hold_seconds"],
                })
        job = enqueue(conn, PREPARE_TRIAL_SESSION, {"session_id": str(session["session_id"])})
        return {"session": session, "job": job}


@router.get("/{session_id}", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def trial_session_detail(session_id: UUID):
    with transaction() as conn:
        return session_detail(conn, trial_repo.get_session(conn, session_id))


@router.post("/{session_id}/bookings", dependencies=[Depends(allow("admin", "operator"))], status_code=201)
def submit_booking(session_id: UUID, payload: SubmitTrialBooking):
    with transaction() as conn:
        return claim_booking(conn, session_id, payload.show_code)


@router.post("/{session_id}/bookings/{booking_id}/cancel",
             dependencies=[Depends(allow("admin", "operator"))])
def cancel_trial_booking(session_id: UUID, booking_id: UUID, payload: CancelTrialBooking):
    with transaction() as conn:
        result = cancel_booking(conn, session_id, booking_id, payload.reason)
        result["session"] = session_detail(conn, trial_repo.get_session(conn, session_id))
        return result


@router.post("/{session_id}/bookings/{booking_id}/practice",
             dependencies=[Depends(allow("admin", "operator"))], status_code=201)
def record_practice(session_id: UUID, booking_id: UUID, payload: CompleteTrialPractice):
    with transaction() as conn:
        return complete_practice(conn, session_id, booking_id, payload)
