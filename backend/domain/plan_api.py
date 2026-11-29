from uuid import UUID

from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain.allocations import change_allocation, review_allocations
from domain.plan_inputs import BuildPlan, SetAllocation
from domain.plan_repo import get_intervals, get_plan, list_plans
from domain.run_sheet import compile_running_sheet, publish_plan, reopen_performance
from domain.show_repo import fetch_performance
from domain.snapshots import planned_snapshot
from domain.tasks import FORECAST_CHANGEOVERS

router = APIRouter(tags=["缓冲与交接"])


@router.get("/performances/{code}/buffers", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def performance_buffers(code: str):
    with transaction() as conn:
        show = fetch_performance(conn, code)
        return {"current_revision": show["revision"], "plans": list_plans(conn, code)}


@router.post("/performances/{code}/buffers", dependencies=[Depends(allow("admin", "operator"))], status_code=202)
def generate_buffers(code: str, request: BuildPlan):
    with transaction() as conn:
        show, _ = planned_snapshot(conn, code, request.revision)
        return enqueue(conn, FORECAST_CHANGEOVERS, {"show_code": code, "revision": show["revision"]})


@router.get("/buffers/{plan_id}", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def buffer_details(plan_id: UUID):
    with transaction() as conn:
        plan = get_plan(conn, plan_id)
        intervals = get_intervals(conn, plan_id)
        return {**plan, "intervals": intervals, "budget_review": review_allocations(plan, intervals)}


@router.patch("/buffers/{plan_id}/allocations/{cue_code}", dependencies=[Depends(allow("admin", "operator"))])
def edit_allocation(plan_id: UUID, cue_code: str, request: SetAllocation):
    with transaction() as conn:
        return change_allocation(conn, plan_id, cue_code, request.allocated_seconds, request.reason)


@router.post("/buffers/{plan_id}/publish")
def publish(plan_id: UUID, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return publish_plan(conn, plan_id, actor["username"])


@router.post("/performances/{code}/reopen", dependencies=[Depends(allow("admin"))])
def reopen(code: str):
    with transaction() as conn:
        return reopen_performance(conn, code)


@router.get("/buffers/{plan_id}/running-sheet", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def running_sheet(plan_id: UUID):
    with transaction() as conn:
        return compile_running_sheet(conn, plan_id)
