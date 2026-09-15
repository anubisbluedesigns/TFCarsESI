-- Twin Falls Cars ESI (Employee Satisfaction Index)
-- Postgres schema for a dedicated Supabase project.
-- Run once in the Supabase SQL Editor (Supabase project -> SQL Editor -> New query).

CREATE SCHEMA IF NOT EXISTS esi;
SET search_path TO esi;

-- One row per survey window (e.g. "Fall 2026"). Only one cycle should be
-- STATUS = 'open' at a time; the app enforces this.
CREATE TABLE IF NOT EXISTS cycles (
    cycle_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label          TEXT NOT NULL,            -- e.g. 'Fall 2026'
    start_date     DATE NOT NULL,
    end_date       DATE NOT NULL,
    status         TEXT NOT NULL DEFAULT 'open',   -- open | closed
    created_by     TEXT NOT NULL,            -- admin email, audit only
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at      TIMESTAMPTZ
);

-- Who can view which store's dashboard. Employees taking the survey do NOT
-- need a row here; this table is only consulted for dashboard access.
CREATE TABLE IF NOT EXISTS access (
    email          TEXT NOT NULL,
    role           TEXT NOT NULL,            -- admin | viewer
    store          TEXT NOT NULL,            -- 'subaru' | 'chevy'
    PRIMARY KEY (email, store)
);

-- One-submission gate. Holds only a salted hash of the employee's email and
-- which cycle they used it on -- never the plaintext email, never linked to
-- responses. Existence of a row = "already submitted this cycle."
CREATE TABLE IF NOT EXISTS submission_gate (
    email_hash     TEXT NOT NULL,
    cycle_id       BIGINT NOT NULL REFERENCES cycles(cycle_id),
    submitted_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (email_hash, cycle_id)
);

-- Running completion counts per store/department, for nudging non-responders.
-- No names, no per-person data.
CREATE TABLE IF NOT EXISTS department_tally (
    cycle_id            BIGINT NOT NULL REFERENCES cycles(cycle_id),
    store               TEXT NOT NULL,
    department          TEXT NOT NULL,       -- 'sales' | 'service'
    submitted_count     INTEGER NOT NULL DEFAULT 0,
    last_submitted_at   TIMESTAMPTZ,
    PRIMARY KEY (cycle_id, store, department)
);

-- Anonymous responses. No email, no hash, no foreign key back to
-- submission_gate -- deliberately unlinkable.
CREATE TABLE IF NOT EXISTS responses (
    response_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id       BIGINT NOT NULL REFERENCES cycles(cycle_id),
    store          TEXT NOT NULL,
    department     TEXT NOT NULL,
    q1_score       INTEGER NOT NULL,         -- great place to buy, 1-10
    q1_reason      TEXT,
    q1_improve     TEXT,
    q2_score       INTEGER NOT NULL,         -- great place to work, 1-10
    q2_reason      TEXT,
    q2_improve     TEXT,
    q3_answer      BOOLEAN NOT NULL,         -- would service here, yes/no
    q3_reason      TEXT,
    q3_improve     TEXT,
    q4_score       INTEGER NOT NULL,         -- overall satisfaction, 1-10
    q4_reason      TEXT,
    q4_improve     TEXT,
    submitted_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- AI-generated synopsis per cycle + store. Regenerable by an admin without
-- re-collecting data.
CREATE TABLE IF NOT EXISTS synopsis (
    cycle_id       BIGINT NOT NULL REFERENCES cycles(cycle_id),
    store          TEXT NOT NULL,
    generated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    themes_json    JSONB,            -- [{name, count, sentiment}, ...]
    flagged_json   JSONB,            -- [{quote, department, reason}, ...]
    summary_text   TEXT,             -- short prose synopsis
    PRIMARY KEY (cycle_id, store)
);

-- The app connects with the Supabase project's direct Postgres connection
-- string (the "postgres" role), which bypasses row level security, so RLS
-- here is a belt-and-suspenders guard against any future client that
-- connects a different way (e.g. the anon/PostgREST API), not the primary
-- access control -- that's enforced in the app itself (lib/queries.py).
ALTER TABLE cycles ENABLE ROW LEVEL SECURITY;
ALTER TABLE access ENABLE ROW LEVEL SECURITY;
ALTER TABLE submission_gate ENABLE ROW LEVEL SECURITY;
ALTER TABLE department_tally ENABLE ROW LEVEL SECURITY;
ALTER TABLE responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE synopsis ENABLE ROW LEVEL SECURITY;

-- Seed the two named admins. Add more rows as needed; store = 'subaru' and
-- 'chevy' both, for cross-store access.
INSERT INTO access (email, role, store) VALUES
    ('christian@twinfallscars.com', 'admin', 'subaru'),
    ('christian@twinfallscars.com', 'admin', 'chevy'),
    ('rob@twinfallscars.com', 'admin', 'subaru'),
    ('rob@twinfallscars.com', 'admin', 'chevy')
ON CONFLICT (email, store) DO NOTHING;
