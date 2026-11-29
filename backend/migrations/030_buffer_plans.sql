CREATE TABLE IF NOT EXISTS buffer_plans (
    plan_id uuid PRIMARY KEY,
    show_code text NOT NULL REFERENCES performances(code),
    show_revision integer NOT NULL CHECK (show_revision >= 1),
    venue text NOT NULL,
    budget_seconds integer NOT NULL CHECK (budget_seconds >= 30),
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'published', 'superseded')),
    training_digest text NOT NULL CHECK (length(training_digest) = 64),
    metrics jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz,
    publisher text,
    CHECK ((state = 'draft') = (published_at IS NULL AND publisher IS NULL)),
    CHECK ((published_at IS NULL) = (publisher IS NULL))
);

CREATE UNIQUE INDEX IF NOT EXISTS one_published_buffer_per_show
    ON buffer_plans (show_code) WHERE state = 'published';

CREATE INDEX IF NOT EXISTS buffer_plans_show_revision
    ON buffer_plans (show_code, show_revision, created_at DESC);

CREATE TABLE IF NOT EXISTS buffer_intervals (
    plan_id uuid REFERENCES buffer_plans(plan_id) ON DELETE CASCADE,
    cue_code text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    scene text NOT NULL,
    hold_seconds integer NOT NULL CHECK (hold_seconds >= 0),
    p50_seconds integer NOT NULL CHECK (p50_seconds >= hold_seconds),
    p90_seconds integer NOT NULL CHECK (p90_seconds >= p50_seconds),
    slot_limit_seconds integer NOT NULL CHECK (slot_limit_seconds > hold_seconds),
    allocated_seconds integer NOT NULL CHECK (allocated_seconds >= p50_seconds),
    adjustment_reason text,
    PRIMARY KEY (plan_id, cue_code),
    UNIQUE (plan_id, ordinal)
);
