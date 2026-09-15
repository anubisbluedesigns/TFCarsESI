"""All SQL for Twin Falls Cars ESI lives here, so lib.db stays generic and
the Streamlit pages stay free of raw SQL. Targets Postgres (Supabase)."""

import datetime as dt

from . import db

STORES = ["subaru", "chevy"]
STORE_LABELS = {"subaru": "Twin Falls Subaru", "chevy": "Twin Falls Chevrolet"}
DEPARTMENTS = ["sales", "service"]
DEPARTMENT_LABELS = {
    "sales": "Sales / Finance / BDC sales",
    "service": "Service / Parts / BDC service / Accounting Office",
}

# Domains that identify a single store. twinfallscars.com is the shared
# umbrella domain and deliberately has no entry here -- those employees are
# still asked which store, rather than something more specific (like a
# building or department qualifier) that would narrow the anonymity pool
# further than it needs to.
STORE_DOMAINS = {
    "twinfalls-subaru.com": "subaru",
    "twinfalls-chevy.com": "chevy",
}


def store_from_email(email: str) -> str | None:
    domain = email.strip().lower().rsplit("@", 1)[-1]
    return STORE_DOMAINS.get(domain)


# ---------- Cycles ----------

def get_open_cycle():
    df = db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE
        FROM ESI.CYCLES
        WHERE STATUS = 'open'
          AND CURRENT_DATE BETWEEN START_DATE AND END_DATE
        ORDER BY CYCLE_ID DESC LIMIT 1
        """
    )
    return None if df.empty else df.iloc[0].to_dict()


def list_cycles():
    return db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE, STATUS, CREATED_AT, CLOSED_AT
        FROM ESI.CYCLES ORDER BY START_DATE DESC
        """
    )


def list_closed_cycles():
    return db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE
        FROM ESI.CYCLES WHERE STATUS = 'closed' ORDER BY START_DATE DESC
        """
    )


def create_cycle(label: str, start_date: dt.date, end_date: dt.date, created_by: str):
    db.execute(
        """
        INSERT INTO ESI.CYCLES (LABEL, START_DATE, END_DATE, STATUS, CREATED_BY)
        VALUES (%s, %s, %s, 'open', %s)
        """,
        (label, start_date, end_date, created_by),
    )


def close_cycle(cycle_id: int):
    db.execute(
        """
        UPDATE ESI.CYCLES SET STATUS = 'closed', CLOSED_AT = NOW()
        WHERE CYCLE_ID = %s
        """,
        (cycle_id,),
    )


# ---------- Access ----------

def get_access(email: str):
    """Returns (role, [stores]) or (None, []) if the person has no dashboard
    access. Role is 'admin' if they are admin on ANY store they can see."""
    df = db.query(
        "SELECT ROLE, STORE FROM ESI.ACCESS WHERE EMAIL = %s",
        (email.strip().lower(),),
    )
    if df.empty:
        return None, []
    role = "admin" if (df["ROLE"] == "admin").any() else "viewer"
    stores = sorted(df["STORE"].tolist())
    return role, stores


# ---------- Submission gate ----------

def has_submitted(email_hash: str, cycle_id: int) -> bool:
    df = db.query(
        "SELECT 1 FROM ESI.SUBMISSION_GATE WHERE EMAIL_HASH = %s AND CYCLE_ID = %s",
        (email_hash, cycle_id),
    )
    return not df.empty


def record_submission(email_hash: str, cycle_id: int, store: str, department: str, answers: dict):
    """Writes the gate row, bumps the department tally, and inserts the
    anonymous response -- as one all-or-nothing transaction. The gate row
    and the response row share no key; nothing joins them back together."""
    statements = [
        (
            "INSERT INTO ESI.SUBMISSION_GATE (EMAIL_HASH, CYCLE_ID) VALUES (%s, %s)",
            (email_hash, cycle_id),
        ),
        (
            """
            INSERT INTO ESI.DEPARTMENT_TALLY (CYCLE_ID, STORE, DEPARTMENT, SUBMITTED_COUNT, LAST_SUBMITTED_AT)
            VALUES (%s, %s, %s, 1, NOW())
            ON CONFLICT (CYCLE_ID, STORE, DEPARTMENT) DO UPDATE SET
                SUBMITTED_COUNT = ESI.DEPARTMENT_TALLY.SUBMITTED_COUNT + 1,
                LAST_SUBMITTED_AT = NOW()
            """,
            (cycle_id, store, department),
        ),
        (
            """
            INSERT INTO ESI.RESPONSES (
                CYCLE_ID, STORE, DEPARTMENT,
                Q1_SCORE, Q1_REASON, Q1_IMPROVE,
                Q2_SCORE, Q2_REASON, Q2_IMPROVE,
                Q3_ANSWER, Q3_REASON, Q3_IMPROVE,
                Q4_SCORE, Q4_REASON, Q4_IMPROVE
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                cycle_id, store, department,
                answers["q1_score"], answers["q1_reason"], answers["q1_improve"],
                answers["q2_score"], answers["q2_reason"], answers["q2_improve"],
                answers["q3_answer"], answers["q3_reason"], answers["q3_improve"],
                answers["q4_score"], answers["q4_reason"], answers["q4_improve"],
            ),
        ),
    ]
    db.execute_many(statements)


# ---------- Dashboard data ----------

def get_department_tally(cycle_id: int, store: str):
    return db.query(
        """
        SELECT DEPARTMENT, SUBMITTED_COUNT, LAST_SUBMITTED_AT
        FROM ESI.DEPARTMENT_TALLY WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )


def get_tally_snapshot(cycle_id: int, store: str):
    """The last twice-daily snapshot for an OPEN cycle -- deliberately not
    live, see the comment on the tally_snapshot table."""
    return db.query(
        """
        SELECT DEPARTMENT, SUBMITTED_COUNT, SNAPSHOT_AT
        FROM ESI.TALLY_SNAPSHOT WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )


def refresh_tally_snapshot_now():
    """Admin-triggered, out-of-schedule snapshot refresh, for verifying the
    pipeline works without waiting for the next 7am/2pm run."""
    db.execute("SELECT ESI.REFRESH_TALLY_SNAPSHOT()")


def get_cycle_kpis(cycle_id: int, store: str):
    df = db.query(
        """
        SELECT
            AVG(Q1_SCORE) AS BUY_AVG,
            AVG(Q2_SCORE) AS WORK_AVG,
            AVG(CASE WHEN Q3_ANSWER THEN 1 ELSE 0 END) * 100 AS SERVICE_YES_PCT,
            AVG(Q4_SCORE) AS OVERALL_AVG,
            COUNT(*) AS RESPONSE_COUNT
        FROM ESI.RESPONSES WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )
    return None if df.empty else df.iloc[0].to_dict()


def get_trend(store: str):
    """Every closed cycle's overall-satisfaction average, by department, in
    chronological order -- the long-term trend line, not just cycle-over-cycle."""
    return db.query(
        """
        SELECT c.LABEL, c.START_DATE, r.DEPARTMENT, AVG(r.Q4_SCORE) AS AVG_SCORE
        FROM ESI.RESPONSES r
        JOIN ESI.CYCLES c ON c.CYCLE_ID = r.CYCLE_ID
        WHERE r.STORE = %s AND c.STATUS = 'closed'
        GROUP BY c.LABEL, c.START_DATE, r.DEPARTMENT
        ORDER BY c.START_DATE ASC
        """,
        (store,),
    )


def get_open_text(cycle_id: int, store: str):
    """All free-text answers for a cycle/store, long-form, for the AI synopsis."""
    return db.query(
        """
        SELECT DEPARTMENT, Q1_REASON, Q1_IMPROVE, Q2_REASON, Q2_IMPROVE,
               Q3_REASON, Q3_IMPROVE, Q4_REASON, Q4_IMPROVE
        FROM ESI.RESPONSES WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )


# ---------- Test cleanup ----------
# For clearing out test submissions made while trying out the survey, so
# they don't skew real results. Responses have no identity to filter by
# (by design), so this works by browsing raw rows, not "delete my data."

def list_responses(cycle_id: int, store: str):
    return db.query(
        """
        SELECT RESPONSE_ID, DEPARTMENT, Q1_SCORE, Q2_SCORE, Q3_ANSWER, Q4_SCORE, SUBMITTED_AT
        FROM ESI.RESPONSES WHERE CYCLE_ID = %s AND STORE = %s
        ORDER BY SUBMITTED_AT DESC
        """,
        (cycle_id, store),
    )


def delete_response(response_id: int):
    """Deletes one response and decrements its department's tally to match,
    as one transaction."""
    df = db.query(
        "SELECT CYCLE_ID, STORE, DEPARTMENT FROM ESI.RESPONSES WHERE RESPONSE_ID = %s",
        (response_id,),
    )
    if df.empty:
        return
    row = df.iloc[0]
    db.execute_many([
        ("DELETE FROM ESI.RESPONSES WHERE RESPONSE_ID = %s", (response_id,)),
        (
            """
            UPDATE ESI.DEPARTMENT_TALLY SET SUBMITTED_COUNT = GREATEST(SUBMITTED_COUNT - 1, 0)
            WHERE CYCLE_ID = %s AND STORE = %s AND DEPARTMENT = %s
            """,
            (int(row["CYCLE_ID"]), row["STORE"], row["DEPARTMENT"]),
        ),
    ])


def clear_my_gate(email_hash: str, cycle_id: int):
    """Lets one person (identified only by their own hash, computed
    client-side from their own email) retake the current cycle's survey
    after testing it."""
    db.execute(
        "DELETE FROM ESI.SUBMISSION_GATE WHERE EMAIL_HASH = %s AND CYCLE_ID = %s",
        (email_hash, cycle_id),
    )


# ---------- Synopsis ----------

def get_synopsis(cycle_id: int, store: str):
    df = db.query(
        "SELECT GENERATED_AT, THEMES_JSON, FLAGGED_JSON, SUMMARY_TEXT FROM ESI.SYNOPSIS WHERE CYCLE_ID = %s AND STORE = %s",
        (cycle_id, store),
    )
    return None if df.empty else df.iloc[0].to_dict()


def save_synopsis(cycle_id: int, store: str, themes_json: str, flagged_json: str, summary_text: str):
    db.execute(
        """
        INSERT INTO ESI.SYNOPSIS (CYCLE_ID, STORE, THEMES_JSON, FLAGGED_JSON, SUMMARY_TEXT)
        VALUES (%s, %s, %s::jsonb, %s::jsonb, %s)
        ON CONFLICT (CYCLE_ID, STORE) DO UPDATE SET
            GENERATED_AT = NOW(),
            THEMES_JSON = EXCLUDED.THEMES_JSON,
            FLAGGED_JSON = EXCLUDED.FLAGGED_JSON,
            SUMMARY_TEXT = EXCLUDED.SUMMARY_TEXT
        """,
        (cycle_id, store, themes_json, flagged_json, summary_text),
    )
