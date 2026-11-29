from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.show_inputs import NewPerformance, Setup
from domain.show_repo import fetch_performance, insert_performance, list_performances, revise_setup

router = APIRouter(prefix="/performances", tags=["演出单"])


@router.get("", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def list_shows():
    with transaction() as conn:
        return list_performances(conn)


@router.post("", dependencies=[Depends(allow("admin", "operator"))], status_code=201)
def create_show(payload: NewPerformance):
    with transaction() as conn:
        return insert_performance(conn, payload.model_dump(mode="json"))


@router.get("/{code}", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def show_detail(code: str):
    with transaction() as conn:
        return fetch_performance(conn, code)


@router.patch("/{code}/setup", dependencies=[Depends(allow("admin", "operator"))])
def set_venue_and_budget(code: str, payload: Setup):
    with transaction() as conn:
        return revise_setup(conn, code, payload.model_dump(mode="json"))
