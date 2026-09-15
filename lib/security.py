"""One-way email hashing for the submission gate.

The plaintext email from Google sign-in is used only in memory, for the
duration of a single request, to compute this hash and to look up the
ACCESS table (dashboard roles). It is never written to any table.
"""

import hashlib

import streamlit as st


def hash_email(email: str) -> str:
    salt = st.secrets["esi"]["email_salt"]
    normalized = email.strip().lower()
    return hashlib.sha256((salt + normalized).encode("utf-8")).hexdigest()


def is_allowed_domain(email: str) -> bool:
    allowed = st.secrets["esi"]["allowed_domain"].lower()
    return email.strip().lower().endswith("@" + allowed)
