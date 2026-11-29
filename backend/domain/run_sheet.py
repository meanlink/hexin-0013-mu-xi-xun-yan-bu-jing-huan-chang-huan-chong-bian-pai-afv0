from core.errors import DomainError
from domain.allocations import lock_plan_and_performance, review_allocations
from domain.plan_inputs import BufferState
from domain.plan_repo import get_intervals, get_plan
from domain.show_inputs import PerformanceState
from domain.show_repo import fetch_performance
from domain.snapshots import require_current_plan


def publish_plan(conn, plan_id, publisher):
    show, plan = lock_plan_and_performance(conn, plan_id)
    require_current_plan(show, plan)
    review = review_allocations(plan, get_intervals(conn, plan_id))
    if review["over_slot_cues"]:
        raise DomainError(409, "allocation exceeds a cue slot: " + ", ".join(review["over_slot_cues"]))
    if review["remaining_seconds"] < 0:
        raise DomainError(409, "allocations exceed the performance changeover budget")
    conn.execute("UPDATE performances SET state = 'locked' WHERE code = %s", (show["code"],))
    return conn.execute(
        """UPDATE buffer_plans SET state = 'published', publisher = %s, published_at = now()
           WHERE plan_id = %s RETURNING *""",
        (publisher, plan_id),
    ).fetchone()


def reopen_performance(conn, show_code):
    show = fetch_performance(conn, show_code, lock=True)
    if show["state"] != PerformanceState.LOCKED:
        raise DomainError(409, "performance has no active published running sheet")
    conn.execute(
        "UPDATE buffer_plans SET state = 'superseded' WHERE show_code = %s AND state = 'published'",
        (show_code,),
    )
    return conn.execute(
        """UPDATE performances SET state = 'planning', revision = revision + 1
           WHERE code = %s RETURNING *""",
        (show_code,),
    ).fetchone()


def compile_running_sheet(conn, plan_id):
    plan = get_plan(conn, plan_id)
    if plan["state"] == BufferState.DRAFT:
        raise DomainError(409, "only signed running sheets may be handed off")
    remaining = plan["budget_seconds"]
    cues = []
    for item in get_intervals(conn, plan_id):
        remaining -= item["allocated_seconds"]
        cues.append({
            "ordinal": item["ordinal"],
            "cue": item["cue_code"],
            "scene": item["scene"],
            "technical_hold_seconds": item["hold_seconds"],
            "allotted_seconds": item["allocated_seconds"],
            "remaining_changeover_budget_seconds": remaining,
        })
    return {
        "performance": plan["show_code"],
        "revision": plan["show_revision"],
        "venue": plan["venue"],
        "state": plan["state"],
        "signed_at": plan["published_at"],
        "signed_by": plan["publisher"],
        "training_digest": plan["training_digest"],
        "cue_calls": cues,
    }
