CREATE TABLE IF NOT EXISTS trial_sessions (
    session_id uuid PRIMARY KEY,
    venue_class text NOT NULL CHECK (venue_class IN ('blackbox', 'proscenium', 'community')),
    venue text NOT NULL,
    trial_date date NOT NULL,
    slot_quota integer NOT NULL CHECK (slot_quota BETWEEN 1 AND 100),
    state text NOT NULL DEFAULT 'preparing'
        CHECK (state IN ('preparing', 'ready', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (venue, trial_date)
);

-- One workload signature per venue class: panels + crew + crossing distance +
-- technical hold. The same code is reused across sessions and rehearsal runs.
CREATE TABLE IF NOT EXISTS trial_move_signatures (
    signature_id text PRIMARY KEY CHECK (signature_id ~ '^[A-Z][A-Z0-9-]{2,23}$'),
    venue_class text NOT NULL CHECK (venue_class IN ('blackbox', 'proscenium', 'community')),
    panels integer NOT NULL CHECK (panels BETWEEN 1 AND 18),
    crew integer NOT NULL CHECK (crew BETWEEN 2 AND 12),
    crossing_m integer NOT NULL CHECK (crossing_m BETWEEN 1 AND 40),
    hold_seconds integer NOT NULL CHECK (hold_seconds BETWEEN 0 AND 90),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (venue_class, panels, crew, crossing_m, hold_seconds)
);

CREATE TABLE IF NOT EXISTS trial_moves (
    session_id uuid NOT NULL REFERENCES trial_sessions(session_id) ON DELETE CASCADE,
    signature_id text NOT NULL REFERENCES trial_move_signatures(signature_id),
    show_code text NOT NULL REFERENCES performances(code) ON DELETE CASCADE,
    cue_code text NOT NULL,
    scene text NOT NULL,
    panels integer NOT NULL CHECK (panels BETWEEN 1 AND 18),
    crew integer NOT NULL CHECK (crew BETWEEN 2 AND 12),
    crossing_m integer NOT NULL CHECK (crossing_m BETWEEN 1 AND 40),
    hold_seconds integer NOT NULL CHECK (hold_seconds BETWEEN 0 AND 90),
    p50_seconds integer CHECK (p50_seconds IS NULL OR p50_seconds >= 1),
    p90_seconds integer CHECK (p90_seconds IS NULL OR p90_seconds >= p50_seconds),
    estimate_reason text,
    practiced boolean NOT NULL DEFAULT false,
    CHECK ((p50_seconds IS NULL) = (p90_seconds IS NULL)),
    CHECK ((p50_seconds IS NULL) = (estimate_reason IS NOT NULL)),
    PRIMARY KEY (session_id, signature_id, show_code, cue_code),
    UNIQUE (session_id, show_code, cue_code),
    CHECK (practiced = false OR p50_seconds IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS trial_moves_session
    ON trial_moves (session_id, signature_id);

CREATE TABLE IF NOT EXISTS trial_bookings (
    booking_id uuid PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES trial_sessions(session_id) ON DELETE CASCADE,
    signature_id text NOT NULL REFERENCES trial_move_signatures(signature_id),
    show_code text NOT NULL REFERENCES performances(code) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'cancelled', 'practiced')),
    shared_group uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    practiced_at timestamptz,
    practice_sample_code text,
    CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL),
    CHECK (status <> 'practiced' OR (practiced_at IS NOT NULL AND practice_sample_code IS NOT NULL))
);

-- A show never holds two active bookings for one session.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking_per_show
    ON trial_bookings (session_id, show_code)
    WHERE status = 'booked';

-- Same day, same venue, identical panels/crew/distance/hold share one
-- appointment: concurrent claims are serialised by the trial_sessions row lock
-- and joining shows reuse the booking's shared_group.
CREATE INDEX IF NOT EXISTS trial_bookings_active_signature
    ON trial_bookings (session_id, signature_id)
    WHERE status = 'booked';
