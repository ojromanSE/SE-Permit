"""Overview / Executive Summary page."""

import streamlit as st
import pandas as pd
import plotly.express as px
from src.analytics import (
    operator_activity_summary,
    monthly_permit_trend,
    identify_drainage_risk,
)


def render(permits: pd.DataFrame, wells: pd.DataFrame, mc_assets: pd.DataFrame):
    st.title("Strategic Market Intelligence System")
    st.markdown("**Executive Overview** — Permian Basin & surrounding areas")

    # ── KPI row ─────────────────────────────────────────────────────
    col1, col2, col3, col4, col5 = st.columns(5)

    last_30 = permits[permits["date_filed"] >= (pd.Timestamp.now() - pd.Timedelta(days=30))]
    prev_30 = permits[
        (permits["date_filed"] >= (pd.Timestamp.now() - pd.Timedelta(days=60)))
        & (permits["date_filed"] < (pd.Timestamp.now() - pd.Timedelta(days=30)))
    ]

    col1.metric("Total Permits (12 mo)", f"{len(permits):,}")
    col2.metric(
        "Permits (Last 30d)",
        f"{len(last_30):,}",
        delta=f"{len(last_30) - len(prev_30):+d} vs prior 30d",
    )
    col3.metric("Active Operators", f"{permits['operator'].nunique()}")
    col4.metric("Completed Wells (24 mo)", f"{len(wells):,}")
    col5.metric("MC Assets Tracked", f"{len(mc_assets)}")

    st.markdown("---")

    # ── Monthly trend ───────────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Monthly Permit Filings")
        trend = monthly_permit_trend(permits)
        fig = px.bar(
            trend, x="month", y="permits",
            labels={"month": "Month", "permits": "Permits Filed"},
            color_discrete_sequence=["#2E86AB"],
        )
        fig.update_layout(height=350, margin=dict(t=10, b=30))
        st.plotly_chart(fig, use_container_width=True)

    with col_right:
        st.subheader("Permits by County")
        county_counts = permits["county"].value_counts().reset_index()
        county_counts.columns = ["county", "permits"]
        fig2 = px.pie(
            county_counts, values="permits", names="county",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig2.update_layout(height=350, margin=dict(t=10, b=10))
        st.plotly_chart(fig2, use_container_width=True)

    # ── Top operators ───────────────────────────────────────────────
    st.subheader("Top Operators by Permit Activity")
    summary = operator_activity_summary(permits).head(10)
    fig3 = px.bar(
        summary, x="total_permits", y="operator", orientation="h",
        color="new_drill_count",
        labels={"total_permits": "Total Permits", "operator": "", "new_drill_count": "New Drill"},
        color_continuous_scale="Teal",
    )
    fig3.update_layout(height=400, yaxis=dict(autorange="reversed"), margin=dict(l=10, t=10))
    st.plotly_chart(fig3, use_container_width=True)

    # ── Threat summary ──────────────────────────────────────────────
    st.subheader("MC Asset Threat Summary")
    risk_df = identify_drainage_risk(mc_assets, wells, permits, radius=2.0)

    def color_risk(val):
        colors = {"Critical": "#ff4444", "High": "#ff8800", "Moderate": "#ffcc00", "Low": "#44bb44"}
        return f"background-color: {colors.get(val, '#ffffff')}; color: black; font-weight: bold"

    styled = risk_df.style.applymap(color_risk, subset=["risk_level"])
    st.dataframe(styled, use_container_width=True, hide_index=True)
