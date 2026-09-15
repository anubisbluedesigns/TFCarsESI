"""Leadership dashboard: quantitative KPIs + trend, completion tally, and
the AI-generated qualitative synopsis. View-only for everyone except the
admin-only "regenerate synopsis" action on the Admin page."""

import altair as alt
import streamlit as st

from lib import queries


def render():
    st.title("Results Dashboard")

    stores = st.session_state["stores"]
    if not stores:
        st.warning("You don't have dashboard access for any store yet. Ask an admin to add you.")
        return

    if len(stores) > 1:
        store = st.selectbox("Store", options=stores, format_func=lambda s: queries.STORE_LABELS[s])
    else:
        store = stores[0]
        st.caption(queries.STORE_LABELS[store])

    open_cycle = queries.get_open_cycle()
    if open_cycle is not None:
        st.subheader(f"In progress: {open_cycle['LABEL']}")
        snapshot = queries.get_tally_snapshot(int(open_cycle["CYCLE_ID"]), store)
        if snapshot.empty:
            st.caption("No completion snapshot yet, the first one lands at the next scheduled update (7am/2pm).")
        else:
            for row in snapshot.itertuples():
                st.write(f"**{queries.DEPARTMENT_LABELS.get(row.DEPARTMENT, row.DEPARTMENT)}** - {row.SUBMITTED_COUNT} submitted")
            st.caption(
                f"As of {snapshot.iloc[0]['SNAPSHOT_AT']}. Updates twice a day (not live), "
                "so an individual submission can't be tied to the moment the count changes."
            )
        st.divider()

    closed_cycles = queries.list_closed_cycles()
    if closed_cycles.empty:
        st.info("No survey cycle has closed yet, full results appear here once one does.")
        return

    cycle_options = {f"{row.LABEL} ({row.START_DATE})": row.CYCLE_ID for row in closed_cycles.itertuples()}
    chosen_label = st.selectbox("Cycle", options=list(cycle_options.keys()))
    cycle_id = int(cycle_options[chosen_label])

    kpis = queries.get_cycle_kpis(cycle_id, store)
    if not kpis or not kpis.get("RESPONSE_COUNT"):
        st.info("No responses recorded for this store in this cycle.")
        return

    st.subheader("This cycle at a glance")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Great place to buy", f"{kpis['BUY_AVG']:.1f} / 10")
    c2.metric("Great place to work", f"{kpis['WORK_AVG']:.1f} / 10")
    c3.metric("Would service here", f"{kpis['SERVICE_YES_PCT']:.0f}%")
    c4.metric("Overall satisfaction", f"{kpis['OVERALL_AVG']:.1f} / 10")
    st.caption(f"{int(kpis['RESPONSE_COUNT'])} responses this cycle")

    st.subheader("Overall satisfaction trend, by department")
    trend = queries.get_trend(store)
    if trend.empty:
        st.caption("Trend appears once more than one cycle has closed.")
    else:
        chart = (
            alt.Chart(trend)
            .mark_line(point=True)
            .encode(
                x=alt.X("LABEL:N", sort=None, title=None),
                y=alt.Y("AVG_SCORE:Q", title="Avg. overall satisfaction (1-10)", scale=alt.Scale(domain=[0, 10])),
                color=alt.Color(
                    "DEPARTMENT:N",
                    title="Department",
                    scale=alt.Scale(
                        domain=["sales", "service"],
                        range=["#B85C2E", "#2E6B66"],
                    ),
                ),
            )
            .properties(height=280)
        )
        st.altair_chart(chart, use_container_width=True)

    st.subheader("Completion this cycle")
    tally = queries.get_department_tally(cycle_id, store)
    for row in tally.itertuples():
        st.write(f"**{queries.DEPARTMENT_LABELS.get(row.DEPARTMENT, row.DEPARTMENT)}** - {row.SUBMITTED_COUNT} submitted")

    st.subheader("Comment themes and flagged feedback")
    synopsis = queries.get_synopsis(cycle_id, store)
    if not synopsis:
        st.info(
            "No synopsis generated for this cycle yet. An admin can generate one from the Admin page."
        )
    else:
        st.caption(f"Generated {synopsis['GENERATED_AT']}")
        st.write(synopsis["SUMMARY_TEXT"])

        themes = synopsis["THEMES_JSON"] or []
        chip_cols = st.columns(min(4, max(1, len(themes))))
        for i, theme in enumerate(themes):
            with chip_cols[i % len(chip_cols)]:
                dot = {"positive": "\U0001f7e2", "mixed": "\U0001f7e1", "negative": "\U0001f534"}.get(theme.get("sentiment"), "⚪")
                st.write(f"{dot} **{theme.get('name')}** - {theme.get('count')} mentions")

        flagged = synopsis["FLAGGED_JSON"] or []
        if flagged:
            st.write("**Flagged for leadership:**")
            for item in flagged:
                with st.container(border=True):
                    st.write(f"“{item.get('quote')}”")
                    st.caption(f"{item.get('department', '')} - {item.get('reason', '')}")

    st.divider()
    st.caption("Use your browser's print function for a clean, printable copy of this report.")
