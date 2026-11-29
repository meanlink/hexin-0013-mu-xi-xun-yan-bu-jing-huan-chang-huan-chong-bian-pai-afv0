CREATE TABLE IF NOT EXISTS performances (
    code text PRIMARY KEY CHECK (code ~ '^[A-Z][A-Z0-9-]{2,23}$'),
    title text NOT NULL,
    venue text NOT NULL,
    venue_class text NOT NULL CHECK (venue_class IN ('blackbox', 'proscenium', 'community')),
    changeover_budget_seconds integer NOT NULL CHECK (changeover_budget_seconds BETWEEN 30 AND 3600),
    revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
    state text NOT NULL DEFAULT 'planning' CHECK (state IN ('planning', 'locked'))
);

CREATE TABLE IF NOT EXISTS scene_cues (
    show_code text REFERENCES performances(code) ON DELETE CASCADE,
    cue_code text CHECK (cue_code ~ '^[A-Z][A-Z0-9-]{2,23}$'),
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    scene text NOT NULL,
    panels integer NOT NULL CHECK (panels BETWEEN 1 AND 18),
    crew integer NOT NULL CHECK (crew BETWEEN 2 AND 12),
    crossing_m integer NOT NULL CHECK (crossing_m BETWEEN 1 AND 40),
    hold_seconds integer NOT NULL CHECK (hold_seconds BETWEEN 0 AND 90),
    slot_limit_seconds integer NOT NULL CHECK (slot_limit_seconds BETWEEN 10 AND 900),
    PRIMARY KEY (show_code, cue_code),
    UNIQUE (show_code, ordinal) DEFERRABLE INITIALLY IMMEDIATE,
    CHECK (hold_seconds < slot_limit_seconds)
);
