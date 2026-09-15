"""Admin-only: open/close survey cycles and regenerate the AI synopsis for a
closed cycle. Deliberately does not manage the ACCESS table -- that's edited
directly in Supabase, see README."""

import datetime as dt

import streamlit as st

from lib import queries
from lib.security import hash_email
from lib.synopsis import generate_synopsis


def render():
    st.title("Admin")

    stores = st.session_state["stores"]

    st.subheader("Survey cycles")
    open_cycle = queries.get_open_cycle()

    if open_cycle is not None:
        st.success(
            f"**{open_cycle['LABEL']}** is open, {open_cycle['START_DATE']} through {open_cycle['END_DATE']}."
        )
        if st.button("Close this cycle now"):
            queries.close_cycle(int(open_cycle["CYCLE_ID"]))
            st.rerun()
        if st.button("Refresh completion snapshot now"):
            queries.refresh_tally_snapshot_now()
            st.success("Snapshot refreshed, check the Dashboard page.")
    else:
        st.info("No cycle is currently open.")
        with st.form("new_cycle_form"):
            label = st.text_input("Cycle label", placeholder="e.g. Fall 2026")
            col1, col2 = st.columns(2)
            start = col1.date_input("Start date", value=dt.date.today())
            end = col2.date_input("End date", value=dt.date.today() + dt.timedelta(days=14))
            open_it = st.form_submit_button("Open this cycle", type="primary")
        if open_it:
            if not label.strip():
                st.error("Give the cycle a label first.")
            elif end < start:
                st.error("End date can't be before the start date.")
            else:
                queries.create_cycle(label.strip(), start, end, st.session_state["email"])
                st.rerun()

    with st.expander("Cycle history"):
        st.dataframe(queries.list_cycles(), hide_index=True, use_container_width=True)

    st.divider()
    st.subheader("Test cleanup")
    st.caption(
        "Responses have no identity attached to them (by design), so this is a raw list, "
        "not \"your\" submissions. Delete rows you recognize as test data before real "
        "results come in, that keeps the department tally and dashboard accurate."
    )

    all_cycles = queries.list_cycles()
    if all_cycles.empty:
        st.caption("No cycles yet.")
    else:
        tc_cycle_options = {f"{row.LABEL} ({row.START_DATE}, {row.STATUS})": row.CYCLE_ID for row in all_cycles.itertuples()}
        tc_chosen = st.selectbox("Cycle", options=list(tc_cycle_options.keys()), key="tc_cycle_select")
        tc_cycle_id = int(tc_cycle_options[tc_chosen])
        tc_store = st.selectbox(
            "Store", options=stores or queries.STORES, format_func=lambda s: queries.STORE_LABELS[s], key="tc_store_select"
        )

        responses = queries.list_responses(tc_cycle_id, tc_store)
        if responses.empty:
            st.caption("No responses recorded for this cycle and store yet.")
        else:
            for row in responses.itertuples():
                cols = st.columns([3, 1, 1, 1, 1, 2, 1])
                cols[0].write(queries.DEPARTMENT_LABELS.get(row.DEPARTMENT, row.DEPARTMENT))
                cols[1].write(f"Q1: {row.Q1_SCORE}")
                cols[2].write(f"Q2: {row.Q2_SCORE}")
                cols[3].write("Svc: Y" if row.Q3_ANSWER else "Svc: N")
                cols[4].write(f"Q4: {row.Q4_SCORE}")
                cols[5].write(str(row.SUBMITTED_AT))
                if cols[6].button("Delete", key=f"del_{row.RESPONSE_ID}"):
                    queries.delete_response(int(row.RESPONSE_ID))
                    st.rerun()

        if open_cycle is not None and int(open_cycle["CYCLE_ID"]) == tc_cycle_id:
            st.write("")
            if st.button("Let me retake this cycle's survey"):
                queries.clear_my_gate(hash_email(st.session_state["email"]), tc_cycle_id)
                st.success("Done, you can go back to the Survey page and submit again.")

    st.divider()
    st.subheader("Regenerate synopsis")
    st.caption(
        "Re-runs the AI theme and comment analysis for a closed cycle without touching the "
        "underlying responses. Use this after adjusting the analysis, no need to re-collect data."
    )

    closed_cycles = queries.list_closed_cycles()
    if closed_cycles.empty:
        st.caption("No closed cycles yet.")
        return

    cycle_options = {f"{row.LABEL} ({row.START_DATE})": row.CYCLE_ID for row in closed_cycles.itertuples()}
    label_map = {v: k for k, v in cycle_options.items()}
    chosen_label = st.selectbox("Cycle", options=list(cycle_options.keys()), key="admin_cycle_select")
    cycle_id = int(cycle_options[chosen_label])
    store = st.selectbox("Store", options=stores or queries.STORES, format_func=lambda s: queries.STORE_LABELS[s])

    if st.button("Generate / regenerate synopsis", type="primary"):
        with st.spinner("Reading responses and generating synopsis..."):
            try:
                cycle_label = label_map[cycle_id].split(" (")[0]
                generate_synopsis(cycle_id, store, cycle_label)
                st.success("Synopsis generated. View it on the Dashboard page.")
            except ValueError as e:
                st.warning(str(e))
