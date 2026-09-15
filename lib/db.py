"""Snowflake connection handling. Talks to snowflake-connector-python
directly (rather than Streamlit's higher-level query wrapper) so the
parameter style and transaction behavior are exactly what's documented,
not an abstraction on top of it.
"""

import pandas as pd
import snowflake.connector
import streamlit as st


@st.cache_resource
def _connection():
    cfg = st.secrets["connections"]["snowflake"]
    return snowflake.connector.connect(
        account=cfg["account"],
        user=cfg["user"],
        password=cfg["password"],
        role=cfg["role"],
        warehouse=cfg["warehouse"],
        database=cfg["database"],
        schema=cfg["schema"],
        client_session_keep_alive=True,
    )


def query(sql: str, params: tuple | list = ()) -> pd.DataFrame:
    """Read-only query, returns a pandas DataFrame."""
    conn = _connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        columns = [c[0] for c in cur.description]
        rows = cur.fetchall()
    return pd.DataFrame(rows, columns=columns)


def execute(sql: str, params: tuple | list = ()):
    """Single write statement (INSERT/UPDATE/MERGE), auto-committed."""
    conn = _connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)


def execute_many(statements: list[tuple[str, tuple]]):
    """Runs several write statements as one all-or-nothing transaction, so a
    submission (gate row + tally bump + response row) either fully lands or
    not at all."""
    conn = _connection()
    conn.autocommit(False)
    try:
        with conn.cursor() as cur:
            for sql, params in statements:
                cur.execute(sql, params)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit(True)
