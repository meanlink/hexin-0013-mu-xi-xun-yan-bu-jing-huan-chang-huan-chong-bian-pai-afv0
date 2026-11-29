from psycopg import sql

from core.errors import DomainError
from domain.show_inputs import PerformanceState


def list_performances(conn):
    return conn.execute(
        """SELECT p.*, count(c.cue_code)::integer AS cue_count FROM performances p
           LEFT JOIN scene_cues c ON c.show_code = p.code GROUP BY p.code
           ORDER BY p.code LIMIT 100"""
    ).fetchall()


def fetch_performance(conn, code, *, lock=False):
    query = sql.SQL("SELECT * FROM performances WHERE code = %s")
    if lock:
        query += sql.SQL(" FOR UPDATE")
    row = conn.execute(query, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "performance not found")
    return row


def fetch_planning_performance(conn, code):
    show = fetch_performance(conn, code, lock=True)
    if show["state"] != PerformanceState.PLANNING:
        raise DomainError(409, "running sheet is locked; reopen the performance first")
    return show


def insert_performance(conn, payload):
    result = conn.execute(
        """INSERT INTO performances (code, title, venue, venue_class, changeover_budget_seconds)
           VALUES (%(code)s, %(title)s, %(venue)s, %(venue_class)s, %(changeover_budget_seconds)s)
           ON CONFLICT (code) DO NOTHING RETURNING *""",
        payload,
    ).fetchone()
    if result is None:
        raise DomainError(409, "performance code already exists")
    return result


def advance_revision(conn, code):
    return conn.execute(
        "UPDATE performances SET revision = revision + 1 WHERE code = %s RETURNING *", (code,)
    ).fetchone()


def revise_setup(conn, code, payload):
    current = fetch_planning_performance(conn, code)
    if all(current[key] == value for key, value in payload.items()):
        return current
    return conn.execute(
        """UPDATE performances SET venue = %(venue)s, venue_class = %(venue_class)s,
             changeover_budget_seconds = %(changeover_budget_seconds)s, revision = revision + 1
           WHERE code = %(code)s RETURNING *""",
        {"code": code, **payload},
    ).fetchone()
