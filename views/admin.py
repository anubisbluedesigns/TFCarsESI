"""Admin-only: open/close survey cycles and regenerate the AI synopsis for a
closed cycle. Deliberately does not manage the ACCESS table -- that's edited
directly in Snowflake, see README."""

import datetime as dt

import streamlit as st

from lib import queries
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
