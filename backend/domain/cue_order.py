from core.errors import DomainError
from domain.show_repo import advance_revision, fetch_planning_performance

MAX_CUES = 60


def current_cues(conn, code):
    return conn.execute(
        "SELECT * FROM scene_cues WHERE show_code = %s ORDER BY ordinal", (code,)
    ).fetchall()


def append_cue(conn, code, payload):
    fetch_planning_performance(conn, code)
    cues = current_cues(conn, code)
    if len(cues) == MAX_CUES:
        raise DomainError(409, "cue count has reached the running-sheet limit")
    row = conn.execute(
        """INSERT INTO scene_cues
           (show_code, cue_code, ordinal, scene, panels, crew, crossing_m, hold_seconds, slot_limit_seconds)
           VALUES (%(show_code)s, %(cue_code)s, %(ordinal)s, %(scene)s, %(panels)s,
                   %(crew)s, %(crossing_m)s, %(hold_seconds)s, %(slot_limit_seconds)s)
           ON CONFLICT (show_code, cue_code) DO NOTHING RETURNING *""",
        {"show_code": code, "ordinal": len(cues) + 1, **payload},
    ).fetchone()
    if row is None:
        raise DomainError(409, "cue code already exists on this performance")
    return {"cue": row, "revision": advance_revision(conn, code)["revision"]}


def reorder_cues(conn, code, order):
    show = fetch_planning_performance(conn, code)
    existing = [cue["cue_code"] for cue in current_cues(conn, code)]
    if len(order) != len(existing) or set(order) != set(existing):
        raise DomainError(409, "cue order must contain every existing cue exactly once")
    if order != existing:
        conn.execute("SET CONSTRAINTS scene_cues_show_code_ordinal_key DEFERRED")
        for ordinal, cue_code in enumerate(order, 1):
            conn.execute(
                "UPDATE scene_cues SET ordinal = %s WHERE show_code = %s AND cue_code = %s",
                (ordinal, code, cue_code),
            )
        show = advance_revision(conn, code)
    return {"revision": show["revision"], "cues": current_cues(conn, code)}


def revise_cue(conn, code, cue_code, payload):
    show = fetch_planning_performance(conn, code)
    current = conn.execute(
        "SELECT * FROM scene_cues WHERE show_code = %s AND cue_code = %s",
        (code, cue_code),
    ).fetchone()
    if current is None:
        raise DomainError(404, "cue not found on this performance")
    if all(current[key] == value for key, value in payload.items()):
        return {"cue": current, "revision": show["revision"]}
    cue = conn.execute(
        """UPDATE scene_cues SET scene = %(scene)s, panels = %(panels)s, crew = %(crew)s,
          crossing_m = %(crossing_m)s, hold_seconds = %(hold_seconds)s,
          slot_limit_seconds = %(slot_limit_seconds)s
          WHERE show_code = %(show_code)s AND cue_code = %(cue_code)s RETURNING *""",
        {"show_code": code, "cue_code": cue_code, **payload},
    ).fetchone()
    return {"cue": cue, "revision": advance_revision(conn, code)["revision"]}
