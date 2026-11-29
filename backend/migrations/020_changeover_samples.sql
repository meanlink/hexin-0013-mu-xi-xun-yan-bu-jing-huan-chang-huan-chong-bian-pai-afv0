CREATE TABLE IF NOT EXISTS changeover_samples (
    sample_code text PRIMARY KEY CHECK (sample_code ~ '^[A-Z][A-Z0-9-]{2,23}$'),
    rehearsal_ref text NOT NULL,
    venue_class text NOT NULL CHECK (venue_class IN ('blackbox', 'proscenium', 'community')),
    measured_on date NOT NULL,
    panels integer NOT NULL CHECK (panels BETWEEN 1 AND 18),
    crew integer NOT NULL CHECK (crew BETWEEN 2 AND 12),
    crossing_m integer NOT NULL CHECK (crossing_m BETWEEN 1 AND 40),
    hold_seconds integer NOT NULL CHECK (hold_seconds BETWEEN 0 AND 90),
    elapsed_seconds integer NOT NULL CHECK (elapsed_seconds BETWEEN 5 AND 900),
    CHECK (elapsed_seconds > hold_seconds)
);

CREATE INDEX IF NOT EXISTS changeover_samples_venue_date
    ON changeover_samples (venue_class, measured_on DESC, sample_code);
