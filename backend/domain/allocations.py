from core.errors import DomainError
from domain.plan_repo import get_intervals, get_plan
from domain.show_repo import fetch_performance
from domain.snapshots import require_current_plan


def lock_plan_and_performance(conn, plan_id):
    # Take locks in performance-first order, matching cue edits and publication.
    show_code = get_plan(conn, plan_id)["show_code"]
    show = fetch_performance(conn, show_code, lock=True)
    return show, get_plan(conn, plan_id)


def change_allocation(conn, plan_id, cue_code, seconds, reason):
    show, plan = lock_plan_and_performance(conn, plan_id)
    require_current_plan(show, plan)
    interval = next((row for row in get_intervals(conn, plan_id) if row["cue_code"] == cue_code), None)
    if interval is None:
        raise DomainError(404, "cue not present in this buffer plan")
    if not interval["p50_seconds"] <= seconds <= interval["slot_limit_seconds"]:
        raise DomainError(409, "allocation must be between the P50 and the cue slot limit")
    return conn.execute(
        """UPDATE buffer_intervals SET allocated_seconds = %s, adjustment_reason = %s
           WHERE plan_id = %s AND cue_code = %s RETURNING *""",
        (seconds, reason, plan_id, cue_code),
    ).fetchone()


def review_allocations(plan, intervals):
    total = sum(row["allocated_seconds"] for row in intervals)
    return {
        "allocated_seconds": total,
        "budget_seconds": plan["budget_seconds"],
        "remaining_seconds": plan["budget_seconds"] - total,
        "over_slot_cues": [
            row["cue_code"] for row in intervals if row["allocated_seconds"] > row["slot_limit_seconds"]
        ],
        "below_p90_cues": [
            row["cue_code"] for row in intervals if row["allocated_seconds"] < row["p90_seconds"]
        ],
    }
