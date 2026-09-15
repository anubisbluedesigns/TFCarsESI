"""Twin Falls Cars ESI -- entry point.

Handles Google sign-in, domain check, and routes to the survey, dashboard,
and admin views based on who is signed in. Individual views live in
views/ and read the signed-in user from st.session_state.
"""

import streamlit as st

from lib.security import is_allowed_domain
from lib.queries import get_access
from views import admin, dashboard, survey

st.set_page_config(page_title="Twin Falls Cars ESI", page_icon="\U0001f3de️", layout="wide")

# Hide Streamlit's own chrome when a dashboard page is sent to a printer,
# so the printed report is just the report.
st.markdown(
    """
    <style>
    @media print {
        [data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stToolbar"] { display: none !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if not st.user.is_logged_in:
    st.title("Twin Falls Cars ESI")
    st.write(
        "The employee satisfaction survey for Twin Falls Subaru and Twin Falls "
        "Chevrolet. Sign in with your workspace account to take the survey or, "
        "if you have dashboard access, to view results."
    )
    st.button("Sign in with Google", on_click=st.login, args=("google",), type="primary")
    st.stop()

email = st.user.email or ""

if not is_allowed_domain(email):
    st.error(f"{email} is not a recognized Twin Falls Cars workspace account.")
    st.button("Sign out", on_click=st.logout)
    st.stop()

role, stores = get_access(email)
st.session_state["email"] = email
st.session_state["role"] = role
st.session_state["stores"] = stores

pages = [st.Page(survey.render, title="Survey", icon="\U0001f4dd", url_path="survey", default=True)]
if role in ("admin", "viewer"):
    pages.append(st.Page(dashboard.render, title="Dashboard", icon="\U0001f4ca", url_path="dashboard"))
if role == "admin":
    pages.append(st.Page(admin.render, title="Admin", icon="\U0001f6e0️", url_path="admin"))

with st.sidebar:
    st.caption(f"Signed in as {email}")
    st.button("Sign out", on_click=st.logout)

nav = st.navigation(pages)
nav.run()
