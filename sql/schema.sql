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

-- Twice-daily snapshot of department_tally for OPEN cycles only. The
-- dashboard reads this instead of the live counts while a cycle is open,
-- so the completion count only ever changes at two fixed times a day
-- (7am/2pm Mountain) rather than the instant someone submits -- that way
-- nobody can spot "the count just moved" and connect it to who they saw
-- step away from their desk a moment earlier, which matters most in small
-- departments. Refreshed by pg_cron, see the schedule below.
CREATE TABLE IF NOT EXISTS tally_snapshot (
    cycle_id         BIGINT NOT NULL REFERENCES cycles(cycle_id),
    store            TEXT NOT NULL,
    department       TEXT NOT NULL,
    submitted_count  INTEGER NOT NULL,
    snapshot_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (cycle_id, store, department)
);

CREATE OR REPLACE FUNCTION refresh_tally_snapshot() RETURNS void AS $$
BEGIN
    INSERT INTO esi.tally_snapshot (cycle_id, store, department, submitted_count, snapshot_at)
    SELECT dt.cycle_id, dt.store, dt.department, dt.submitted_count, NOW()
    FROM esi.department_tally dt
    JOIN esi.cycles c ON c.cycle_id = dt.cycle_id
    WHERE c.status = 'open'
    ON CONFLICT (cycle_id, store, department) DO UPDATE SET
        submitted_count = EXCLUDED.submitted_count,
        snapshot_at = EXCLUDED.snapshot_at;
END;
$$ LANGUAGE plpgsql;

-- Requires the pg_cron extension (Supabase dashboard -> Database ->
-- Extensions -> enable "pg_cron"). Times are UTC; 13:00/20:00 UTC is
-- 7am/2pm Mountain Daylight Time. Mountain Standard Time (winter) is one
-- hour behind MDT, so the snapshot will land around 6am/1pm local time
-- for the few weeks either side of the DST changeover -- close enough for
-- a progress check, adjust the two schedule times below if that matters.
SELECT cron.schedule('esi-tally-morning', '0 13 * * *', 'SELECT esi.refresh_tally_snapshot();');
SELECT cron.schedule('esi-tally-afternoon', '0 20 * * *', 'SELECT esi.refresh_tally_snapshot();');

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
ALTER TABLE tally_snapshot ENABLE ROW LEVEL SECURITY;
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
