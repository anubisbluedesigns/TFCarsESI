-- Twin Falls Cars ESI (Employee Satisfaction Index)
-- Snowflake schema. Run once as an admin role.
-- Replace <YOUR_DATABASE> with the target database name.

CREATE SCHEMA IF NOT EXISTS <YOUR_DATABASE>.ESI;
USE SCHEMA <YOUR_DATABASE>.ESI;

-- One row per survey window (e.g. "Fall 2026"). Only one cycle should be
-- STATUS = 'open' at a time; the app enforces this.
CREATE TABLE IF NOT EXISTS CYCLES (
    CYCLE_ID       INTEGER AUTOINCREMENT PRIMARY KEY,
    LABEL          STRING NOT NULL,          -- e.g. 'Fall 2026'
    START_DATE     DATE NOT NULL,
    END_DATE       DATE NOT NULL,
    STATUS         STRING NOT NULL DEFAULT 'open',   -- open | closed
    CREATED_BY     STRING NOT NULL,          -- admin email, audit only
    CREATED_AT     TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    CLOSED_AT      TIMESTAMP_NTZ
);

-- Who can view which store's dashboard. Employees taking the survey do NOT
-- need a row here; this table is only consulted for dashboard access.
CREATE TABLE IF NOT EXISTS ACCESS (
    EMAIL          STRING NOT NULL,
    ROLE           STRING NOT NULL,          -- admin | viewer
    STORE          STRING NOT NULL,          -- 'subaru' | 'chevy'
    PRIMARY KEY (EMAIL, STORE)
);

-- One-submission gate. Holds only a salted hash of the employee's email and
-- which cycle they used it on -- never the plaintext email, never linked to
-- RESPONSES. Existence of a row = "already submitted this cycle."
CREATE TABLE IF NOT EXISTS SUBMISSION_GATE (
    EMAIL_HASH     STRING NOT NULL,
    CYCLE_ID       INTEGER NOT NULL REFERENCES CYCLES(CYCLE_ID),
    SUBMITTED_AT   TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    PRIMARY KEY (EMAIL_HASH, CYCLE_ID)
);

-- Running completion counts per store/department, for nudging non-responders.
-- No names, no per-person data.
CREATE TABLE IF NOT EXISTS DEPARTMENT_TALLY (
    CYCLE_ID       INTEGER NOT NULL REFERENCES CYCLES(CYCLE_ID),
    STORE          STRING NOT NULL,
    DEPARTMENT     STRING NOT NULL,          -- 'sales' | 'service'
    SUBMITTED_COUNT INTEGER NOT NULL DEFAULT 0,
    LAST_SUBMITTED_AT TIMESTAMP_NTZ,
    PRIMARY KEY (CYCLE_ID, STORE, DEPARTMENT)
);

-- Anonymous responses. No email, no hash, no foreign key back to
-- SUBMISSION_GATE -- deliberately unlinkable.
CREATE TABLE IF NOT EXISTS RESPONSES (
    RESPONSE_ID    INTEGER AUTOINCREMENT PRIMARY KEY,
    CYCLE_ID       INTEGER NOT NULL REFERENCES CYCLES(CYCLE_ID),
    STORE          STRING NOT NULL,
    DEPARTMENT     STRING NOT NULL,
    Q1_SCORE       INTEGER NOT NULL,         -- great place to buy, 1-10
    Q1_REASON      STRING,
    Q1_IMPROVE     STRING,
    Q2_SCORE       INTEGER NOT NULL,         -- great place to work, 1-10
    Q2_REASON      STRING,
    Q2_IMPROVE     STRING,
    Q3_ANSWER      BOOLEAN NOT NULL,         -- would service here, yes/no
    Q3_REASON      STRING,
    Q3_IMPROVE     STRING,
    Q4_SCORE       INTEGER NOT NULL,         -- overall satisfaction, 1-10
    Q4_REASON      STRING,
    Q4_IMPROVE     STRING,
    SUBMITTED_AT   TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP()
);

-- AI-generated synopsis per cycle + store. Regenerable by an admin without
-- re-collecting data.
CREATE TABLE IF NOT EXISTS SYNOPSIS (
    CYCLE_ID       INTEGER NOT NULL REFERENCES CYCLES(CYCLE_ID),
    STORE          STRING NOT NULL,
    GENERATED_AT   TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    THEMES_JSON    VARIANT,          -- [{name, count, sentiment}, ...]
    FLAGGED_JSON   VARIANT,          -- [{quote, department, reason}, ...]
    SUMMARY_TEXT   STRING,           -- short prose synopsis
    PRIMARY KEY (CYCLE_ID, STORE)
);

-- Seed the two named admins. Add more rows as needed; STORE = 'subaru' and
-- 'chevy' both, for cross-store access.
MERGE INTO ACCESS AS tgt
USING (
    SELECT 'christian@twinfallscars.com' AS EMAIL, 'admin' AS ROLE, 'subaru' AS STORE
    UNION ALL SELECT 'christian@twinfallscars.com', 'admin', 'chevy'
    UNION ALL SELECT 'rob@twinfallscars.com', 'admin', 'subaru'
    UNION ALL SELECT 'rob@twinfallscars.com', 'admin', 'chevy'
) AS src
ON tgt.EMAIL = src.EMAIL AND tgt.STORE = src.STORE
WHEN NOT MATCHED THEN INSERT (EMAIL, ROLE, STORE) VALUES (src.EMAIL, src.ROLE, src.STORE);
