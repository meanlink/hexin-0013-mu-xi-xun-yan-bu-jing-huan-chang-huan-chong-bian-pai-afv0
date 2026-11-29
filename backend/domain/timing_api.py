from typing import Annotated

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.show_inputs import VenueClass
from domain.timing_inputs import MeasuredChangeover
from domain.timing_repo import insert_sample, recent_samples, sample_count_by_venue

router = APIRouter(prefix="/changeover-samples", tags=["换景实测"])


@router.get("", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def timing_history(venue_class: VenueClass, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    with transaction() as conn:
        return recent_samples(conn, venue_class.value, limit)


@router.get("/coverage", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def timing_coverage():
    with transaction() as conn:
        return sample_count_by_venue(conn)


@router.post("", dependencies=[Depends(allow("admin", "operator"))], status_code=201)
def record_changeover(payload: MeasuredChangeover):
    with transaction() as conn:
        return insert_sample(conn, payload.model_dump(mode="json"))
