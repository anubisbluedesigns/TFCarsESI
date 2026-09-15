"""All SQL for Twin Falls Cars ESI lives here, so lib.db stays generic and
the Streamlit pages stay free of raw SQL."""

import datetime as dt

from . import db

STORES = ["subaru", "chevy"]
STORE_LABELS = {"subaru": "Twin Falls Subaru", "chevy": "Twin Falls Chevrolet"}
DEPARTMENTS = ["sales", "service"]
DEPARTMENT_LABELS = {
    "sales": "Sales / Finance / BDC sales",
    "service": "Service / Parts / BDC service / Accounting Office",
}


# ---------- Cycles ----------

def get_open_cycle():
    df = db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE
        FROM CYCLES
        WHERE STATUS = 'open'
          AND CURRENT_DATE() BETWEEN START_DATE AND END_DATE
        ORDER BY CYCLE_ID DESC LIMIT 1
        """
    )
    return None if df.empty else df.iloc[0].to_dict()


def list_cycles():
    return db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE, STATUS, CREATED_AT, CLOSED_AT
        FROM CYCLES ORDER BY START_DATE DESC
        """
    )


def list_closed_cycles():
    return db.query(
        """
        SELECT CYCLE_ID, LABEL, START_DATE, END_DATE
        FROM CYCLES WHERE STATUS = 'closed' ORDER BY START_DATE DESC
        """
    )


def create_cycle(label: str, start_date: dt.date, end_date: dt.date, created_by: str):
    db.execute(
        """
        INSERT INTO CYCLES (LABEL, START_DATE, END_DATE, STATUS, CREATED_BY)
        VALUES (%s, %s, %s, 'open', %s)
        """,
        (label, start_date, end_date, created_by),
    )


def close_cycle(cycle_id: int):
    db.execute(
        """
        UPDATE CYCLES SET STATUS = 'closed', CLOSED_AT = CURRENT_TIMESTAMP()
        WHERE CYCLE_ID = %s
        """,
        (cycle_id,),
    )


# ---------- Access ----------

def get_access(email: str):
    """Returns (role, [stores]) or (None, []) if the person has no dashboard
    access. Role is 'admin' if they are admin on ANY store they can see."""
    df = db.query(
        "SELECT ROLE, STORE FROM ACCESS WHERE EMAIL = %s",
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
        "SELECT 1 FROM SUBMISSION_GATE WHERE EMAIL_HASH = %s AND CYCLE_ID = %s",
        (email_hash, cycle_id),
    )
    return not df.empty


def record_submission(email_hash: str, cycle_id: int, store: str, department: str, answers: dict):
    """Writes the gate row, bumps the department tally, and inserts the
    anonymous response -- as one all-or-nothing transaction. The gate row
    and the response row share no key; nothing joins them back together."""
    statements = [
        (
            "INSERT INTO SUBMISSION_GATE (EMAIL_HASH, CYCLE_ID) VALUES (%s, %s)",
            (email_hash, cycle_id),
        ),
        (
            """
            MERGE INTO DEPARTMENT_TALLY AS tgt
            USING (SELECT %s AS CYCLE_ID, %s AS STORE, %s AS DEPARTMENT) AS src
            ON tgt.CYCLE_ID = src.CYCLE_ID AND tgt.STORE = src.STORE AND tgt.DEPARTMENT = src.DEPARTMENT
            WHEN MATCHED THEN UPDATE SET
                SUBMITTED_COUNT = tgt.SUBMITTED_COUNT + 1,
                LAST_SUBMITTED_AT = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN INSERT (CYCLE_ID, STORE, DEPARTMENT, SUBMITTED_COUNT, LAST_SUBMITTED_AT)
                VALUES (src.CYCLE_ID, src.STORE, src.DEPARTMENT, 1, CURRENT_TIMESTAMP())
            """,
            (cycle_id, store, department),
        ),
        (
            """
            INSERT INTO RESPONSES (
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
        FROM DEPARTMENT_TALLY WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )


def get_cycle_kpis(cycle_id: int, store: str):
    df = db.query(
        """
        SELECT
            AVG(Q1_SCORE) AS BUY_AVG,
            AVG(Q2_SCORE) AS WORK_AVG,
            AVG(IFF(Q3_ANSWER, 1, 0)) * 100 AS SERVICE_YES_PCT,
            AVG(Q4_SCORE) AS OVERALL_AVG,
            COUNT(*) AS RESPONSE_COUNT
        FROM RESPONSES WHERE CYCLE_ID = %s AND STORE = %s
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
        FROM RESPONSES r
        JOIN CYCLES c ON c.CYCLE_ID = r.CYCLE_ID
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
        FROM RESPONSES WHERE CYCLE_ID = %s AND STORE = %s
        """,
        (cycle_id, store),
    )


# ---------- Synopsis ----------

def get_synopsis(cycle_id: int, store: str):
    df = db.query(
        "SELECT GENERATED_AT, THEMES_JSON, FLAGGED_JSON, SUMMARY_TEXT FROM SYNOPSIS WHERE CYCLE_ID = %s AND STORE = %s",
        (cycle_id, store),
    )
    return None if df.empty else df.iloc[0].to_dict()


def save_synopsis(cycle_id: int, store: str, themes_json: str, flagged_json: str, summary_text: str):
    db.execute(
        """
        MERGE INTO SYNOPSIS AS tgt
        USING (SELECT %s AS CYCLE_ID, %s AS STORE) AS src
        ON tgt.CYCLE_ID = src.CYCLE_ID AND tgt.STORE = src.STORE
        WHEN MATCHED THEN UPDATE SET
            GENERATED_AT = CURRENT_TIMESTAMP(), THEMES_JSON = PARSE_JSON(%s),
            FLAGGED_JSON = PARSE_JSON(%s), SUMMARY_TEXT = %s
        WHEN NOT MATCHED THEN INSERT (CYCLE_ID, STORE, THEMES_JSON, FLAGGED_JSON, SUMMARY_TEXT)
            VALUES (src.CYCLE_ID, src.STORE, PARSE_JSON(%s), PARSE_JSON(%s), %s)
        """,
        (
            cycle_id, store,
            themes_json, flagged_json, summary_text,
            themes_json, flagged_json, summary_text,
        ),
    )
