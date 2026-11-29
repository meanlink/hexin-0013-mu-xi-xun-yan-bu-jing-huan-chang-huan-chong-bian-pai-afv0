from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.cue_order import append_cue, current_cues, reorder_cues, revise_cue
from domain.show_inputs import CueSetup, NewCue, ReorderCues
from domain.show_repo import fetch_performance

router = APIRouter(prefix="/performances/{code}/cues", tags=["幕序"])


@router.get("", dependencies=[Depends(allow("admin", "operator", "viewer"))])
def list_cues(code: str):
    with transaction() as conn:
        show = fetch_performance(conn, code)
        return {"revision": show["revision"], "cues": current_cues(conn, code)}


@router.post("", dependencies=[Depends(allow("admin", "operator"))], status_code=201)
def add_cue(code: str, payload: NewCue):
    with transaction() as conn:
        return append_cue(conn, code, payload.model_dump(mode="json"))


@router.patch("/order", dependencies=[Depends(allow("admin", "operator"))])
def set_order(code: str, payload: ReorderCues):
    with transaction() as conn:
        return reorder_cues(conn, code, payload.cue_codes)


@router.put("/{cue_code}", dependencies=[Depends(allow("admin", "operator"))])
def change_cue(code: str, cue_code: str, payload: CueSetup):
    with transaction() as conn:
        return revise_cue(conn, code, cue_code, payload.model_dump(mode="json"))
