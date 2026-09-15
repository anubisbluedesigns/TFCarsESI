"""Postgres (Supabase) connection handling. Talks to psycopg2 directly,
same pattern as the Service BDC app's db_pg.py, connecting with the
project's direct connection string rather than going through
PostgREST/the Supabase client library.
"""

import pandas as pd
import psycopg2
import streamlit as st


@st.cache_resource
def _connection():
    conn = psycopg2.connect(st.secrets["esi"]["database_url"])
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SET search_path TO esi")
    return conn


def query(sql: str, params: tuple | list = ()) -> pd.DataFrame:
    """Read-only query, returns a pandas DataFrame with UPPERCASE column
    names (matching the rest of the app, which was written against
    Snowflake's default uppercase column behavior)."""
    conn = _connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        columns = [c.name.upper() for c in cur.description]
        rows = cur.fetchall()
    return pd.DataFrame(rows, columns=columns)


def execute(sql: str, params: tuple | list = ()):
    """Single write statement (INSERT/UPDATE/UPSERT), auto-committed."""
    conn = _connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)


def execute_many(statements: list[tuple[str, tuple]]):
    """Runs several write statements as one all-or-nothing transaction, so a
    submission (gate row + tally bump + response row) either fully lands or
    not at all."""
    conn = _connection()
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            for sql, params in statements:
                cur.execute(sql, params)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
