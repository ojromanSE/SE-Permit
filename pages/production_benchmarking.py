"""Production Performance Benchmarking page."""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import production_benchmarks


def render(wells: pd.DataFrame):
    st.title("Production Performance Benchmarking")
    st.markdown("Early-time results from offset operator wells")

    # ── Filters ─────────────────────────────────────────────────────
    with st.expander("Filters", expanded=True):
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            sel_ops = st.multiselect("Operator", sorted(wells["operator"].unique()), default=[])
        with fc2:
            sel_forms = st.multiselect("Formation", sorted(wells["formation"].unique()), default=[])
        with fc3:
            sel_counties = st.multiselect("County", sorted(wells["county"].unique()), default=[])

    df = wells.copy()
    if sel_ops:
        df = df[df["operator"].isin(sel_ops)]
    if sel_forms:
        df = df[df["formation"].isin(sel_forms)]
    if sel_counties:
        df = df[df["county"].isin(sel_counties)]

    # ── KPIs ────────────────────────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Wells", f"{len(df):,}")
    c2.metric("Avg IP30 Oil (bbl/d)", f"{df['ip30_oil_bpd'].mean():,.0f}")
    c3.metric("Avg IP30 Gas (mcf/d)", f"{df['ip30_gas_mcfd'].mean():,.0f}")
    c4.metric("Avg 180-Day Cum (bbl)", f"{df['cum_oil_180d_bbl'].mean():,.0f}")
    c5.metric("Avg Well Cost ($MM)", f"${df['well_cost_mm'].mean():.1f}")

    st.markdown("---")

    # ── Operator benchmarks ─────────────────────────────────────────
    st.subheader("Operator Production Benchmarks")
    bench = production_benchmarks(df)
    for col in ["avg_ip30_oil", "avg_ip30_gas", "avg_cum_180", "avg_lateral_ft"]:
        bench[col] = bench[col].round(0).astype(int)
    bench["avg_cost_mm"] = bench["avg_cost_mm"].round(2)

    # Highlight MC
    def highlight_mc(row):
        if row["operator"] == "MC Energy Partners":
            return ["background-color: #e6f3ff"] * len(row)
        return [""] * len(row)

    st.dataframe(
        bench.style.apply(highlight_mc, axis=1),
        use_container_width=True, hide_index=True,
    )

    # ── IP30 comparison charts ──────────────────────────────────────
    st.subheader("IP30 Oil Performance Comparison")
    col_l, col_r = st.columns(2)

    with col_l:
        fig1 = px.bar(
            bench.head(15), x="avg_ip30_oil", y="operator",
            orientation="h",
            color="avg_ip30_oil",
            color_continuous_scale="RdYlGn",
            labels={"avg_ip30_oil": "Avg IP30 Oil (bbl/d)", "operator": ""},
        )
        fig1.update_layout(height=400, yaxis=dict(autorange="reversed"), margin=dict(t=10))
        st.plotly_chart(fig1, use_container_width=True)

    with col_r:
        fig2 = px.scatter(
            bench, x="avg_cost_mm", y="avg_ip30_oil",
            size="well_count", color="operator",
            labels={
                "avg_cost_mm": "Avg Well Cost ($MM)",
                "avg_ip30_oil": "Avg IP30 Oil (bbl/d)",
            },
            title="Capital Efficiency: Cost vs Production",
        )
        fig2.update_layout(height=400, margin=dict(t=30))
        st.plotly_chart(fig2, use_container_width=True)

    # ── Formation-level benchmarks ──────────────────────────────────
    st.subheader("Production by Formation")
    form_bench = df.groupby("formation").agg(
        wells=("well_id", "count"),
        avg_ip30=("ip30_oil_bpd", "mean"),
        p10_ip30=("ip30_oil_bpd", lambda x: np.percentile(x, 90)),
        p50_ip30=("ip30_oil_bpd", lambda x: np.percentile(x, 50)),
        p90_ip30=("ip30_oil_bpd", lambda x: np.percentile(x, 10)),
        avg_cum_180=("cum_oil_180d_bbl", "mean"),
    ).reset_index().sort_values("avg_ip30", ascending=False)

    for col in form_bench.columns[1:]:
        form_bench[col] = form_bench[col].round(0).astype(int)

    st.dataframe(form_bench, use_container_width=True, hide_index=True)

    col_a, col_b = st.columns(2)
    with col_a:
        fig3 = px.box(
            df, x="formation", y="ip30_oil_bpd",
            color="formation",
            labels={"ip30_oil_bpd": "IP30 Oil (bbl/d)", "formation": ""},
        )
        fig3.update_layout(height=400, showlegend=False, xaxis_tickangle=-45, margin=dict(t=10))
        st.plotly_chart(fig3, use_container_width=True)

    with col_b:
        fig4 = px.box(
            df, x="formation", y="cum_oil_180d_bbl",
            color="formation",
            labels={"cum_oil_180d_bbl": "180-Day Cum Oil (bbl)", "formation": ""},
        )
        fig4.update_layout(height=400, showlegend=False, xaxis_tickangle=-45, margin=dict(t=10))
        st.plotly_chart(fig4, use_container_width=True)

    # ── Time-series: well performance over time ─────────────────────
    st.subheader("Well Performance Trend Over Time")
    df["comp_quarter"] = df["completion_date"].dt.to_period("Q").dt.to_timestamp()
    quarterly = df.groupby("comp_quarter").agg(
        avg_ip30=("ip30_oil_bpd", "mean"),
        avg_cum_180=("cum_oil_180d_bbl", "mean"),
        wells=("well_id", "count"),
    ).reset_index()

    fig5 = go.Figure()
    fig5.add_trace(go.Bar(
        x=quarterly["comp_quarter"], y=quarterly["wells"],
        name="Wells Completed", marker_color="#CCCCCC", yaxis="y2",
    ))
    fig5.add_trace(go.Scatter(
        x=quarterly["comp_quarter"], y=quarterly["avg_ip30"],
        name="Avg IP30 Oil", line=dict(color="#2E86AB", width=3),
    ))
    fig5.update_layout(
        height=400,
        yaxis=dict(title="IP30 Oil (bbl/d)"),
        yaxis2=dict(title="Wells Completed", overlaying="y", side="right"),
        margin=dict(t=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig5, use_container_width=True)

    # ── Normalized production (per 1000 ft lateral) ─────────────────
    st.subheader("Normalized Production (per 1,000 ft lateral)")
    df["ip30_per_1000ft"] = df["ip30_oil_bpd"] / (df["lateral_length_ft"] / 1000)

    op_norm = df.groupby("operator").agg(
        avg_ip30_per_1000ft=("ip30_per_1000ft", "mean"),
        wells=("well_id", "count"),
    ).reset_index().sort_values("avg_ip30_per_1000ft", ascending=False)
    op_norm["avg_ip30_per_1000ft"] = op_norm["avg_ip30_per_1000ft"].round(0).astype(int)

    fig6 = px.bar(
        op_norm.head(15), x="avg_ip30_per_1000ft", y="operator",
        orientation="h",
        color="avg_ip30_per_1000ft",
        color_continuous_scale="Viridis",
        labels={"avg_ip30_per_1000ft": "IP30 per 1,000ft (bbl/d)", "operator": ""},
    )
    fig6.update_layout(height=400, yaxis=dict(autorange="reversed"), margin=dict(t=10))
    st.plotly_chart(fig6, use_container_width=True)
