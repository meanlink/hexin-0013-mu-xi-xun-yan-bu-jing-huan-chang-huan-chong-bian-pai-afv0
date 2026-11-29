from core.errors import DomainError
from domain.plan_repo import insert_plan
from domain.quantiles import fit_intervals
from domain.snapshots import planned_snapshot
from domain.timing_repo import recent_samples
from domain import trial_repo
from domain.trial_estimates import estimate_signature

FORECAST_CHANGEOVERS = "forecast_scene_changeovers"
PREPARE_TRIAL_SESSION = "prepare_trial_session"


def run(conn, kind, payload):
    if kind == FORECAST_CHANGEOVERS:
        return _forecast(conn, payload)
    if kind == PREPARE_TRIAL_SESSION:
        return _prepare_trial(conn, payload)
    raise DomainError(422, "unknown changeover task")


def _forecast(conn, payload):
    show, cues = planned_snapshot(conn, payload["show_code"], payload["revision"])
    history = recent_samples(conn, show["venue_class"], 400)
    intervals, metrics, digest = fit_intervals(history, cues)
    plan_id = insert_plan(conn, show, intervals, metrics, digest)
    return {
        "plan_id": str(plan_id),
        "show_code": show["code"],
        "revision": show["revision"],
        "predicted_cues": len(intervals),
        "training_digest": digest,
    }


def _prepare_trial(conn, payload):
    session = trial_repo.get_session(conn, payload["session_id"])
    history = recent_samples(conn, session["venue_class"], 400)
    signatures = {}
    for move in trial_repo.list_moves(conn, session["session_id"]):
        if move["signature_id"] in signatures:
            continue
        signatures[move["signature_id"]] = estimate_signature(move, history)
    for signature_id, estimate in signatures.items():
        trial_repo.update_estimate(conn, session["session_id"], signature_id, estimate)
    trial_repo.mark_session_ready(conn, session["session_id"])
    return {
        "session_id": str(session["session_id"]),
        "moves": len(trial_repo.list_moves(conn, session["session_id"])),
        "estimable_signatures": sum(
            1 for estimate in signatures.values() if estimate["p50_seconds"] is not None
        ),
        "unestimable_signatures": sum(
            1 for estimate in signatures.values() if estimate["p50_seconds"] is None
        ),
    }
