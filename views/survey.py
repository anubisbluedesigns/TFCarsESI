"""The employee-facing survey. One scrolling form, matching the four
questions from the original paper survey, plus a store and department
picker up front."""

import streamlit as st

from lib import queries
from lib.security import hash_email


def render():
    st.title("Employee Satisfaction Survey")

    cycle = queries.get_open_cycle()
    if cycle is None:
        st.info("There is no survey open right now. Check back during the next survey window.")
        return

    email_hash = hash_email(st.session_state["email"])
    cycle_id = int(cycle["CYCLE_ID"])

    if st.session_state.get("just_submitted_cycle") == cycle_id or queries.has_submitted(email_hash, cycle_id):
        st.success(f"You've already completed the {cycle['LABEL']} survey. Thank you.")
        return

    st.caption(f"{cycle['LABEL']} cycle · open through {cycle['END_DATE']}")

    st.info(
        "**Before you start:** if you leave before finishing, your answers will not be "
        "saved, you can restart the survey next time you sign in. Once you hit submit, "
        "your answers are final, they cannot be changed or resubmitted. This survey is "
        "anonymous, your answers are never linked back to your account.",
        icon="ℹ️",
    )

    auto_store = queries.store_from_email(st.session_state["email"])

    with st.form("survey_form", clear_on_submit=False):
        if auto_store:
            store = auto_store
            st.caption(f"Store: {queries.STORE_LABELS[store]}")
        else:
            store = st.radio(
                "Which store would you like your survey counted toward?",
                options=queries.STORES,
                format_func=lambda s: queries.STORE_LABELS[s],
                index=None,
            )
        department = st.radio(
            "Which department are you currently working in?",
            options=queries.DEPARTMENTS,
            format_func=lambda d: queries.DEPARTMENT_LABELS[d],
            index=None,
        )

        st.divider()
        st.subheader("1. Is this a great place to purchase a vehicle?")
        q1_score = st.select_slider("Score (1 = lowest, 10 = highest)", options=list(range(1, 11)), key="q1_score")
        q1_reason = st.text_area("What is the reason for the score you gave?", key="q1_reason")
        q1_improve = st.text_area("What could be done to cause your score to be higher?", key="q1_improve")

        st.divider()
        st.subheader("2. How would you rate this as a great place to work?")
        q2_score = st.select_slider("Score (1 = lowest, 10 = highest)", options=list(range(1, 11)), key="q2_score")
        q2_reason = st.text_area("What is the reason for the score you gave?", key="q2_reason")
        q2_improve = st.text_area("How could your work experience, knowledge, etc. be improved?", key="q2_improve")

        st.divider()
        st.subheader("3. Would you bring your own vehicle here for service?")
        q3_answer = st.radio("Yes or no", options=["Yes", "No"], index=None, key="q3_answer")
        q3_reason = st.text_area("What is the primary reason for the answer you gave?", key="q3_reason")
        q3_improve = st.text_area("Are there any improvements that could be made?", key="q3_improve")

        st.divider()
        st.subheader("4. What is your overall satisfaction with this store?")
        q4_score = st.select_slider("Score (1 = lowest, 10 = highest)", options=list(range(1, 11)), key="q4_score")
        q4_reason = st.text_area("What is the primary reason for the score you gave?", key="q4_reason")
        q4_improve = st.text_area(
            "What is the most important thing that could be done differently to raise your score?",
            key="q4_improve",
        )

        submitted = st.form_submit_button("Submit", type="primary")

    if not submitted:
        return

    missing = []
    if store is None:
        missing.append("store")
    if department is None:
        missing.append("department")
    if q3_answer is None:
        missing.append("question 3 (yes/no)")

    if missing:
        st.error("Please fill in: " + ", ".join(missing) + ".")
        return

    answers = {
        "q1_score": q1_score, "q1_reason": q1_reason, "q1_improve": q1_improve,
        "q2_score": q2_score, "q2_reason": q2_reason, "q2_improve": q2_improve,
        "q3_answer": q3_answer == "Yes", "q3_reason": q3_reason, "q3_improve": q3_improve,
        "q4_score": q4_score, "q4_reason": q4_reason, "q4_improve": q4_improve,
    }

    # Re-check right before writing -- closes the gap between page load and
    # submit if the same person somehow has two tabs open.
    if queries.has_submitted(email_hash, cycle_id):
        st.success(f"You've already completed the {cycle['LABEL']} survey. Thank you.")
        return

    queries.record_submission(email_hash, cycle_id, store, department, answers)
    st.session_state["just_submitted_cycle"] = cycle_id
    st.success("Thank you. Your response has been submitted and cannot be changed.")
    st.rerun()
