"""Offset Well Analysis page."""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import find_offset_wells, find_offset_permits, compute_threat_score


def render(permits: pd.DataFrame, wells: pd.DataFrame, mc_assets: pd.DataFrame):
    st.title("Offset Well Analysis")
    st.markdown("Detailed review of wells and permits within customizable radius of MC assets")

    # ── Asset & radius selection ────────────────────────────────────
    col1, col2 = st.columns([2, 1])
    with col1:
        selected_asset = st.selectbox(
            "Select MC Asset", mc_assets["asset_name"].tolist()
        )
    with col2:
        radius = st.slider("Radius (miles)", 0.5, 5.0, 2.0, 0.25)

    asset = mc_assets[mc_assets["asset_name"] == selected_asset].iloc[0]

    # ── Find offsets ────────────────────────────────────────────────
    offset_w = find_offset_wells(asset["latitude"], asset["longitude"], wells, radius)
    offset_p = find_offset_permits(asset["latitude"], asset["longitude"], permits, radius)

    # Exclude MC's own wells/permits for competitive analysis
    comp_wells = offset_w[offset_w["operator"] != "MC Energy Partners"]
    comp_permits = offset_p[offset_p["operator"] != "MC Energy Partners"]

    # ── KPIs ────────────────────────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Offset Wells", len(offset_w))
    c2.metric("Competitor Wells", len(comp_wells))
    c3.metric("Offset Permits", len(offset_p))
    c4.metric("Competitor Permits", len(comp_permits))
    threat = compute_threat_score(asset, comp_permits, comp_wells)
    c5.metric("Threat Score", f"{threat['total']}/100")

    st.markdown("---")

    # ── Map ─────────────────────────────────────────────────────────
    st.subheader(f"Map — {selected_asset} ({radius} mi radius)")

    map_data = []
    # Asset
    map_data.append({
        "lat": asset["latitude"], "lon": asset["longitude"],
        "type": "MC Asset", "label": asset["asset_name"], "size": 20,
    })
    # Offset wells
    for _, w in offset_w.iterrows():
        map_data.append({
            "lat": w["latitude"], "lon": w["longitude"],
            "type": "MC Well" if w["operator"] == "MC Energy Partners" else "Competitor Well",
            "label": f"{w['operator']} — {w['well_id']}",
            "size": 8,
        })
    # Offset permits
    for _, p in offset_p.iterrows():
        map_data.append({
            "lat": p["latitude"], "lon": p["longitude"],
            "type": "MC Permit" if p["operator"] == "MC Energy Partners" else "Competitor Permit",
            "label": f"{p['operator']} — {p['permit_id']}",
            "size": 6,
        })

    map_df = pd.DataFrame(map_data)
    color_map = {
        "MC Asset": "#FF0000",
        "MC Well": "#0066FF",
        "MC Permit": "#00AAFF",
        "Competitor Well": "#FF8800",
        "Competitor Permit": "#FFCC00",
    }

    fig_map = px.scatter_mapbox(
        map_df, lat="lat", lon="lon", color="type",
        hover_name="label", size="size",
        color_discrete_map=color_map,
        zoom=10,
        center={"lat": asset["latitude"], "lon": asset["longitude"]},
        mapbox_style="open-street-map",
    )
    fig_map.update_layout(height=500, margin=dict(t=0, b=0, l=0, r=0))
    st.plotly_chart(fig_map, use_container_width=True)

    # ── Competitor breakdown ────────────────────────────────────────
    st.subheader("Competitor Operator Breakdown")
    col_l, col_r = st.columns(2)

    with col_l:
        if not comp_wells.empty:
            op_wells = comp_wells["operator"].value_counts().reset_index()
            op_wells.columns = ["operator", "wells"]
            fig = px.bar(
                op_wells, x="wells", y="operator", orientation="h",
                title="Competitor Wells by Operator",
                color_discrete_sequence=["#FF8800"],
            )
            fig.update_layout(height=300, yaxis=dict(autorange="reversed"), margin=dict(t=30))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No competitor wells in radius.")

    with col_r:
        if not comp_wells.empty:
            form_wells = comp_wells["formation"].value_counts().reset_index()
            form_wells.columns = ["formation", "wells"]
            fig2 = px.pie(form_wells, values="wells", names="formation", title="By Formation")
            fig2.update_layout(height=300, margin=dict(t=30))
            st.plotly_chart(fig2, use_container_width=True)

    # ── Distance distribution ───────────────────────────────────────
    if not offset_w.empty:
        st.subheader("Distance Distribution of Offset Wells")
        fig3 = px.histogram(
            offset_w, x="distance_mi", nbins=20,
            color="operator",
            labels={"distance_mi": "Distance (mi)", "count": "Wells"},
        )
        fig3.update_layout(height=300, margin=dict(t=10))
        st.plotly_chart(fig3, use_container_width=True)

    # ── Production comparison ───────────────────────────────────────
    if not offset_w.empty:
        st.subheader("Offset Well Production Comparison")
        col_a, col_b = st.columns(2)

        with col_a:
            fig4 = px.box(
                offset_w, x="operator", y="ip30_oil_bpd",
                title="IP30 Oil (bbl/d) by Operator",
                color="operator",
            )
            fig4.update_layout(height=350, showlegend=False, xaxis_tickangle=-45, margin=dict(t=30))
            st.plotly_chart(fig4, use_container_width=True)

        with col_b:
            fig5 = px.scatter(
                offset_w, x="lateral_length_ft", y="ip30_oil_bpd",
                color="operator", size="stage_count",
                title="IP30 vs Lateral Length",
                labels={"lateral_length_ft": "Lateral (ft)", "ip30_oil_bpd": "IP30 Oil (bbl/d)"},
            )
            fig5.update_layout(height=350, margin=dict(t=30))
            st.plotly_chart(fig5, use_container_width=True)

    # ── Threat score details ────────────────────────────────────────
    st.subheader("Threat Score Breakdown")
    tc1, tc2, tc3, tc4 = st.columns(4)
    tc1.metric("Permit Density", f"{threat['permit_density']}/30")
    tc2.metric("Recent Activity", f"{threat['recent_activity']}/25")
    tc3.metric("Operator Count", f"{threat['operator_count']}/20")
    tc4.metric("Proximity Pressure", f"{threat['proximity_pressure']}/25")

    # ── Tables ──────────────────────────────────────────────────────
    with st.expander("Offset Wells Detail"):
        st.dataframe(offset_w, use_container_width=True, hide_index=True)

    with st.expander("Offset Permits Detail"):
        st.dataframe(offset_p, use_container_width=True, hide_index=True)
