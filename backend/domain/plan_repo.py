from uuid import uuid4

from psycopg.types.json import Jsonb

from core.errors import DomainError


def list_plans(conn, show_code):
    return conn.execute(
        """SELECT plan_id, show_revision, state, created_at, published_at
           FROM buffer_plans WHERE show_code = %s ORDER BY created_at DESC, plan_id LIMIT 50""",
        (show_code,),
    ).fetchall()


def get_plan(conn, plan_id):
    row = conn.execute("SELECT * FROM buffer_plans WHERE plan_id = %s", (plan_id,)).fetchone()
    if row is None:
        raise DomainError(404, "buffer plan not found")
    return row


def get_intervals(conn, plan_id):
    return conn.execute(
        "SELECT * FROM buffer_intervals WHERE plan_id = %s ORDER BY ordinal",
        (plan_id,),
    ).fetchall()


def insert_plan(conn, show, intervals, metrics, digest):
    plan_id = uuid4()
    conn.execute(
        """INSERT INTO buffer_plans (plan_id, show_code, show_revision, venue, budget_seconds,
             training_digest, metrics) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (plan_id, show["code"], show["revision"], show["venue"], show["changeover_budget_seconds"],
         digest, Jsonb(metrics)),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO buffer_intervals
               (plan_id, cue_code, ordinal, scene, hold_seconds, p50_seconds, p90_seconds,
                slot_limit_seconds, allocated_seconds)
               VALUES (%(plan_id)s, %(cue_code)s, %(ordinal)s, %(scene)s, %(hold_seconds)s,
                       %(p50_seconds)s, %(p90_seconds)s, %(slot_limit_seconds)s, %(p90_seconds)s)""",
            [{"plan_id": plan_id, **estimate} for estimate in intervals],
        )
    return plan_id
