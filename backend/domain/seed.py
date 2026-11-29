from domain.fixtures import CUES, SHOW, timing_samples
from domain.timing_repo import insert_sample


def seed(conn):
    inserted_show = conn.execute(
        """INSERT INTO performances (code, title, venue, venue_class, changeover_budget_seconds)
           VALUES (%(code)s, %(title)s, %(venue)s, %(venue_class)s, %(changeover_budget_seconds)s)
           ON CONFLICT (code) DO NOTHING RETURNING code""",
        SHOW,
    ).fetchone()
    if inserted_show is not None:
        with conn.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO scene_cues (show_code, ordinal, cue_code, scene, panels, crew,
                  crossing_m, hold_seconds, slot_limit_seconds) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                [(SHOW["code"], ordinal, *cue) for ordinal, cue in enumerate(CUES, 1)],
            )
    for sample in timing_samples():
        insert_sample(conn, sample, idempotent=True)
