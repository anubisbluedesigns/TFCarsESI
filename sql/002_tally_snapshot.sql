-- Migration for a database that already ran the original schema.sql.
-- Run once in the Supabase SQL Editor. Also requires enabling the pg_cron
-- extension first: Supabase dashboard -> Database -> Extensions -> search
-- "pg_cron" -> enable.

SET search_path TO esi;

CREATE TABLE IF NOT EXISTS tally_snapshot (
    cycle_id         BIGINT NOT NULL REFERENCES cycles(cycle_id),
    store            TEXT NOT NULL,
    department       TEXT NOT NULL,
    submitted_count  INTEGER NOT NULL,
    snapshot_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (cycle_id, store, department)
);

ALTER TABLE tally_snapshot ENABLE ROW LEVEL SECURITY;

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

-- Times are UTC; 13:00/20:00 UTC is 7am/2pm Mountain Daylight Time. During
-- Mountain Standard Time (winter) this lands around 6am/1pm local instead --
-- adjust these two times when that matters.
SELECT cron.schedule('esi-tally-morning', '0 13 * * *', 'SELECT esi.refresh_tally_snapshot();');
SELECT cron.schedule('esi-tally-afternoon', '0 20 * * *', 'SELECT esi.refresh_tally_snapshot();');

-- Run once immediately so there's data to see before the first scheduled run.
SELECT esi.refresh_tally_snapshot();
