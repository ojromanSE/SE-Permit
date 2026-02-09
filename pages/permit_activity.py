"""Permit Activity Dashboard page."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import operator_activity_summary, monthly_permit_trend, operator_monthly_trend


def render(permits: pd.DataFrame):
    st.title("Permit Activity Dashboard")
    st.markdown("New permits by operator, county, and formation")

    # ── Filters ─────────────────────────────────────────────────────
    with st.expander("Filters", expanded=True):
        fcol1, fcol2, fcol3, fcol4 = st.columns(4)
        with fcol1:
            sel_operators = st.multiselect(
                "Operator", sorted(permits["operator"].unique()), default=[]
            )
        with fcol2:
            sel_counties = st.multiselect(
                "County", sorted(permits["county"].unique()), default=[]
            )
        with fcol3:
            sel_formations = st.multiselect(
                "Formation", sorted(permits["formation"].unique()), default=[]
            )
        with fcol4:
            sel_types = st.multiselect(
                "Permit Type", sorted(permits["permit_type"].unique()), default=[]
            )

    df = permits.copy()
    if sel_operators:
        df = df[df["operator"].isin(sel_operators)]
    if sel_counties:
        df = df[df["county"].isin(sel_counties)]
    if sel_formations:
        df = df[df["formation"].isin(sel_formations)]
    if sel_types:
        df = df[df["permit_type"].isin(sel_types)]

    # ── KPIs ────────────────────────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Filtered Permits", f"{len(df):,}")
    c2.metric("Operators", df["operator"].nunique())
    c3.metric("Counties", df["county"].nunique())
    c4.metric("Avg Lateral (ft)", f"{df['planned_lateral_ft'].mean():,.0f}")

    st.markdown("---")

    # ── Monthly trend ───────────────────────────────────────────────
    st.subheader("Monthly Permit Trend")
    trend = monthly_permit_trend(df)
    fig = px.area(
        trend, x="month", y="permits",
        labels={"month": "Month", "permits": "Permits"},
        color_discrete_sequence=["#2E86AB"],
    )
    fig.update_layout(height=300, margin=dict(t=10, b=30))
    st.plotly_chart(fig, use_container_width=True)

    # ── Operator trend ──────────────────────────────────────────────
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("Operator Monthly Trend (Top 8)")
        op_trend = operator_monthly_trend(df)
        if not op_trend.empty:
            fig2 = px.line(
                op_trend, x="month", y="permits", color="operator",
                labels={"month": "Month", "permits": "Permits", "operator": "Operator"},
            )
            fig2.update_layout(height=350, margin=dict(t=10))
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No data for selected filters.")

    with col_r:
        st.subheader("Permits by Formation")
        form_counts = df["formation"].value_counts().reset_index()
        form_counts.columns = ["formation", "count"]
        fig3 = px.bar(
            form_counts, x="count", y="formation", orientation="h",
            color_discrete_sequence=["#A23B72"],
            labels={"count": "Permits", "formation": ""},
        )
        fig3.update_layout(height=350, yaxis=dict(autorange="reversed"), margin=dict(t=10))
        st.plotly_chart(fig3, use_container_width=True)

    # ── Permit type breakdown ───────────────────────────────────────
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Permit Types")
        type_counts = df["permit_type"].value_counts().reset_index()
        type_counts.columns = ["type", "count"]
        fig4 = px.pie(type_counts, values="count", names="type", hole=0.4)
        fig4.update_layout(height=300, margin=dict(t=10))
        st.plotly_chart(fig4, use_container_width=True)

    with col_b:
        st.subheader("County Heatmap")
        county_month = df.copy()
        county_month["month"] = county_month["date_filed"].dt.strftime("%Y-%m")
        pivot = county_month.groupby(["county", "month"]).size().reset_index(name="count")
        if not pivot.empty:
            fig5 = px.density_heatmap(
                pivot, x="month", y="county", z="count",
                color_continuous_scale="Teal",
                labels={"month": "Month", "county": "County", "count": "Permits"},
            )
            fig5.update_layout(height=300, margin=dict(t=10))
            st.plotly_chart(fig5, use_container_width=True)

    # ── Operator summary table ──────────────────────────────────────
    st.subheader("Operator Activity Summary")
    summary = operator_activity_summary(df)
    st.dataframe(summary, use_container_width=True, hide_index=True)

    # ── Raw data ────────────────────────────────────────────────────
    with st.expander("View Raw Permit Data"):
        st.dataframe(
            df.sort_values("date_filed", ascending=False),
            use_container_width=True,
            hide_index=True,
        )
