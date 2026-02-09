"""Completion Design Tracking page."""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import completion_design_stats


def render(wells: pd.DataFrame):
    st.title("Completion Design Tracking")
    st.markdown("Analysis of stage count, lateral length, and proppant trends")

    # ── Filters ─────────────────────────────────────────────────────
    with st.expander("Filters", expanded=True):
        fc1, fc2 = st.columns(2)
        with fc1:
            sel_ops = st.multiselect("Operator", sorted(wells["operator"].unique()), default=[])
        with fc2:
            sel_forms = st.multiselect("Formation", sorted(wells["formation"].unique()), default=[])

    df = wells.copy()
    if sel_ops:
        df = df[df["operator"].isin(sel_ops)]
    if sel_forms:
        df = df[df["formation"].isin(sel_forms)]

    # ── KPIs ────────────────────────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Wells", f"{len(df):,}")
    c2.metric("Avg Lateral (ft)", f"{df['lateral_length_ft'].mean():,.0f}")
    c3.metric("Avg Stages", f"{df['stage_count'].mean():.0f}")
    c4.metric("Avg Proppant/ft (lbs)", f"{(df['proppant_lbs'] / df['lateral_length_ft']).mean():,.0f}")
    c5.metric("Avg Fluid/ft (bbl)", f"{(df['fluid_bbl'] / df['lateral_length_ft']).mean():.1f}")

    st.markdown("---")

    # ── Trends over time ────────────────────────────────────────────
    st.subheader("Completion Design Trends Over Time")
    df["quarter"] = df["completion_date"].dt.to_period("Q").dt.to_timestamp()
    quarterly = df.groupby("quarter").agg(
        avg_lateral=("lateral_length_ft", "mean"),
        avg_stages=("stage_count", "mean"),
        avg_proppant_per_ft=("proppant_lbs", lambda x: (x / df.loc[x.index, "lateral_length_ft"]).mean()),
        avg_fluid_per_ft=("fluid_bbl", lambda x: (x / df.loc[x.index, "lateral_length_ft"]).mean()),
    ).reset_index()

    col_l, col_r = st.columns(2)
    with col_l:
        fig1 = go.Figure()
        fig1.add_trace(go.Scatter(
            x=quarterly["quarter"], y=quarterly["avg_lateral"],
            name="Avg Lateral (ft)", line=dict(color="#2E86AB", width=2),
        ))
        fig1.update_layout(title="Lateral Length Trend", height=300, margin=dict(t=30))
        st.plotly_chart(fig1, use_container_width=True)

    with col_r:
        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(
            x=quarterly["quarter"], y=quarterly["avg_stages"],
            name="Avg Stages", line=dict(color="#A23B72", width=2),
        ))
        fig2.update_layout(title="Stage Count Trend", height=300, margin=dict(t=30))
        st.plotly_chart(fig2, use_container_width=True)

    col_a, col_b = st.columns(2)
    with col_a:
        fig3 = go.Figure()
        fig3.add_trace(go.Scatter(
            x=quarterly["quarter"], y=quarterly["avg_proppant_per_ft"],
            name="Proppant/ft (lbs)", line=dict(color="#F18F01", width=2),
        ))
        fig3.update_layout(title="Proppant Intensity Trend", height=300, margin=dict(t=30))
        st.plotly_chart(fig3, use_container_width=True)

    with col_b:
        fig4 = go.Figure()
        fig4.add_trace(go.Scatter(
            x=quarterly["quarter"], y=quarterly["avg_fluid_per_ft"],
            name="Fluid/ft (bbl)", line=dict(color="#44BB44", width=2),
        ))
        fig4.update_layout(title="Fluid Intensity Trend", height=300, margin=dict(t=30))
        st.plotly_chart(fig4, use_container_width=True)

    # ── Formation comparison ────────────────────────────────────────
    st.subheader("Completion Design by Formation")
    form_stats = completion_design_stats(df)
    if not form_stats.empty:
        for col in ["avg_lateral_ft", "avg_stages", "avg_proppant_lbs", "avg_fluid_bbl", "avg_proppant_per_ft", "avg_ip30_oil"]:
            form_stats[col] = form_stats[col].round(0).astype(int)
        st.dataframe(form_stats, use_container_width=True, hide_index=True)

    # ── Scatter: proppant vs production ─────────────────────────────
    st.subheader("Proppant Loading vs Production")
    df["proppant_per_ft"] = df["proppant_lbs"] / df["lateral_length_ft"]

    fig5 = px.scatter(
        df, x="proppant_per_ft", y="ip30_oil_bpd",
        color="formation", size="stage_count",
        hover_data=["operator", "lateral_length_ft"],
        labels={
            "proppant_per_ft": "Proppant per ft (lbs)",
            "ip30_oil_bpd": "IP30 Oil (bbl/d)",
        },
        opacity=0.6,
    )
    fig5.update_layout(height=450, margin=dict(t=10))
    st.plotly_chart(fig5, use_container_width=True)

    # ── Operator comparison ─────────────────────────────────────────
    st.subheader("Operator Completion Design Comparison")
    op_design = df.groupby("operator").agg(
        wells=("well_id", "count"),
        avg_lateral=("lateral_length_ft", "mean"),
        avg_stages=("stage_count", "mean"),
        avg_proppant_per_ft=("proppant_per_ft", "mean"),
        avg_ip30=("ip30_oil_bpd", "mean"),
    ).reset_index().sort_values("wells", ascending=False)

    for col in ["avg_lateral", "avg_stages", "avg_proppant_per_ft", "avg_ip30"]:
        op_design[col] = op_design[col].round(0).astype(int)

    st.dataframe(op_design, use_container_width=True, hide_index=True)

    # ── Stage spacing analysis ──────────────────────────────────────
    st.subheader("Stage Spacing Analysis")
    df["stage_spacing_ft"] = df["lateral_length_ft"] / df["stage_count"]

    fig6 = px.histogram(
        df, x="stage_spacing_ft", color="formation", nbins=30,
        labels={"stage_spacing_ft": "Stage Spacing (ft)"},
        barmode="overlay", opacity=0.7,
    )
    fig6.update_layout(height=350, margin=dict(t=10))
    st.plotly_chart(fig6, use_container_width=True)
