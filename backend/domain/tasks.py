from core.errors import DomainError
from domain.plan_repo import insert_plan
from domain.quantiles import fit_intervals
from domain.snapshots import planned_snapshot
from domain.timing_repo import recent_samples

FORECAST_CHANGEOVERS = "forecast_scene_changeovers"


def run(conn, kind, payload):
    if kind != FORECAST_CHANGEOVERS:
        raise DomainError(422, "unknown changeover task")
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
