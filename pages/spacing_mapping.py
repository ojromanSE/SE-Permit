"""Spacing Unit Mapping page."""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import spacing_density


def render(permits: pd.DataFrame, wells: pd.DataFrame, mc_assets: pd.DataFrame):
    st.title("Spacing Unit Mapping")
    st.markdown("Visual representation of competitive drilling density")

    # ── Filters ─────────────────────────────────────────────────────
    col1, col2, col3 = st.columns(3)
    with col1:
        sel_county = st.multiselect(
            "County", sorted(permits["county"].unique()), default=[]
        )
    with col2:
        sel_formation = st.multiselect(
            "Formation", sorted(permits["formation"].unique()), default=[]
        )
    with col3:
        grid_res = st.select_slider(
            "Grid Resolution",
            options=[0.02, 0.03, 0.05, 0.08, 0.10],
            value=0.05,
        )

    filt_w = wells.copy()
    filt_p = permits.copy()
    if sel_county:
        filt_w = filt_w[filt_w["county"].isin(sel_county)]
        filt_p = filt_p[filt_p["county"].isin(sel_county)]
    if sel_formation:
        filt_w = filt_w[filt_w["formation"].isin(sel_formation)]
        filt_p = filt_p[filt_p["formation"].isin(sel_formation)]

    # ── KPIs ────────────────────────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Wells", f"{len(filt_w):,}")
    c2.metric("Permits", f"{len(filt_p):,}")
    c3.metric("Total Activity", f"{len(filt_w) + len(filt_p):,}")
    c4.metric("Counties", f"{filt_w['county'].nunique() + filt_p['county'].nunique()}")

    st.markdown("---")

    # ── Density heatmap on scatter_mapbox ───────────────────────────
    st.subheader("Drilling Density Map")

    # Build combined scatter for map
    well_pts = filt_w[["latitude", "longitude", "operator", "county", "formation"]].copy()
    well_pts["type"] = "Completed Well"
    permit_pts = filt_p[["latitude", "longitude", "operator", "county", "formation"]].copy()
    permit_pts["type"] = "Permit"
    asset_pts = mc_assets[["latitude", "longitude", "asset_name", "county", "formation"]].copy()
    asset_pts["operator"] = "MC Energy Partners"
    asset_pts.rename(columns={"asset_name": "operator"}, inplace=True)
    # keep operator for hover
    asset_pts_display = mc_assets.copy()
    asset_pts["type"] = "MC Asset"

    combined = pd.concat([well_pts, permit_pts, asset_pts], ignore_index=True)

    color_map = {
        "Completed Well": "#2E86AB",
        "Permit": "#FFCC00",
        "MC Asset": "#FF0000",
    }

    fig = px.scatter_mapbox(
        combined, lat="latitude", lon="longitude",
        color="type",
        hover_data=["operator", "county", "formation"],
        color_discrete_map=color_map,
        zoom=6,
        center={"lat": 31.7, "lon": -102.5},
        mapbox_style="open-street-map",
        opacity=0.7,
    )
    fig.update_layout(height=550, margin=dict(t=0, b=0, l=0, r=0))
    st.plotly_chart(fig, use_container_width=True)

    # ── Grid density chart ──────────────────────────────────────────
    st.subheader("Density Grid Analysis")
    density = spacing_density(filt_w, filt_p, grid_size=grid_res)

    if not density.empty:
        fig2 = px.scatter(
            density, x="lon_bin", y="lat_bin", size="count", color="count",
            color_continuous_scale="YlOrRd",
            labels={"lon_bin": "Longitude", "lat_bin": "Latitude", "count": "Well + Permit Count"},
            size_max=30,
        )
        # overlay MC assets
        for _, a in mc_assets.iterrows():
            fig2.add_trace(go.Scatter(
                x=[a["longitude"]], y=[a["latitude"]],
                mode="markers+text",
                marker=dict(size=14, color="red", symbol="diamond"),
                text=[a["asset_name"]],
                textposition="top center",
                name=a["asset_name"],
                showlegend=False,
            ))
        fig2.update_layout(height=500, margin=dict(t=10))
        st.plotly_chart(fig2, use_container_width=True)

    # ── County density table ────────────────────────────────────────
    st.subheader("Activity Density by County")
    county_stats = pd.DataFrame({
        "county": sorted(set(filt_w["county"].unique()) | set(filt_p["county"].unique())),
    })
    well_counts = filt_w["county"].value_counts().to_dict()
    permit_counts = filt_p["county"].value_counts().to_dict()
    county_stats["completed_wells"] = county_stats["county"].map(well_counts).fillna(0).astype(int)
    county_stats["permits"] = county_stats["county"].map(permit_counts).fillna(0).astype(int)
    county_stats["total_activity"] = county_stats["completed_wells"] + county_stats["permits"]
    county_stats = county_stats.sort_values("total_activity", ascending=False)

    st.dataframe(county_stats, use_container_width=True, hide_index=True)

    # ── Formation density ───────────────────────────────────────────
    st.subheader("Activity by Formation and County")
    form_county = filt_w.groupby(["county", "formation"]).size().reset_index(name="wells")
    if not form_county.empty:
        fig3 = px.treemap(
            form_county, path=["county", "formation"], values="wells",
            color="wells", color_continuous_scale="Teal",
        )
        fig3.update_layout(height=450, margin=dict(t=10))
        st.plotly_chart(fig3, use_container_width=True)
