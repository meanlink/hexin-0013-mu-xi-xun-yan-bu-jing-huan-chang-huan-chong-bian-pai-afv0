from core.errors import DomainError


def insert_sample(conn, payload, *, idempotent=False):
    row = conn.execute(
        """INSERT INTO changeover_samples
           (sample_code, rehearsal_ref, venue_class, measured_on, panels, crew, crossing_m, hold_seconds,
            elapsed_seconds)
           VALUES (%(sample_code)s, %(rehearsal_ref)s, %(venue_class)s, %(measured_on)s,
                   %(panels)s, %(crew)s, %(crossing_m)s, %(hold_seconds)s, %(elapsed_seconds)s)
           ON CONFLICT (sample_code) DO NOTHING RETURNING *""",
        payload,
    ).fetchone()
    if row is None and not idempotent:
        raise DomainError(409, "measurement code already recorded")
    return row


def recent_samples(conn, venue_class, limit):
    return conn.execute(
        """SELECT * FROM changeover_samples WHERE venue_class = %s
           ORDER BY measured_on DESC, sample_code DESC LIMIT %s""",
        (venue_class, limit),
    ).fetchall()


def sample_count_by_venue(conn):
    return conn.execute(
        """SELECT venue_class, count(*)::integer AS samples
           FROM changeover_samples GROUP BY venue_class ORDER BY venue_class"""
    ).fetchall()
