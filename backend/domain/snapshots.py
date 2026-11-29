from core.errors import DomainError
from domain.cue_order import current_cues
from domain.show_inputs import PerformanceState
from domain.show_repo import fetch_performance


def planned_snapshot(conn, show_code, expected_revision=None):
    show = fetch_performance(conn, show_code, lock=True)
    if show["state"] != PerformanceState.PLANNING:
        raise DomainError(409, "the performance already has a locked running sheet")
    if expected_revision is not None and expected_revision != show["revision"]:
        raise DomainError(409, "cue revision changed after the work was requested")
    cues = current_cues(conn, show_code)
    if len(cues) < 2:
        raise DomainError(409, "at least two scene cues are required for a running sheet")
    return show, cues


def require_current_plan(show, plan):
    if show["revision"] != plan["show_revision"]:
        raise DomainError(409, "cue revision changed; queue a fresh buffer plan")
    if show["state"] != PerformanceState.PLANNING or plan["state"] != "draft":
        raise DomainError(409, "only a draft on an open performance can be changed or published")
