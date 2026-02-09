"""Strategic Applications page — drainage risk, M&A targets, tech adoption."""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from src.analytics import (
    identify_drainage_risk,
    detect_stressed_operators,
    find_offset_wells,
    find_offset_permits,
    completion_design_stats,
    production_benchmarks,
)


def render(permits: pd.DataFrame, wells: pd.DataFrame, mc_assets: pd.DataFrame):
    st.title("Strategic Applications")

    tab1, tab2, tab3, tab4 = st.tabs([
        "Lease Retention / Drainage Risk",
        "Development Acceleration",
        "Technology Adoption Tracking",
        "M&A Target Identification",
    ])

    # ═══════════════════════════════════════════════════════════════
    # TAB 1: Lease Retention / Drainage Risk
    # ═══════════════════════════════════════════════════════════════
    with tab1:
        st.subheader("Lease Retention Optimization")
        st.markdown("Identify acreage at risk from offset drainage")

        radius = st.slider("Analysis Radius (miles)", 0.5, 3.0, 1.5, 0.25, key="drain_radius")
        risk_df = identify_drainage_risk(mc_assets, wells, permits, radius=radius)

        # Threat score gauge-style
        st.markdown("#### Asset Risk Overview")
        cols = st.columns(len(risk_df))
        for i, (_, row) in enumerate(risk_df.iterrows()):
            with cols[i % len(cols)]:
                color = {
                    "Critical": "🔴", "High": "🟠", "Moderate": "🟡", "Low": "🟢"
                }.get(row["risk_level"], "⚪")
                st.markdown(f"**{row['asset_name']}**")
                st.markdown(f"{color} {row['risk_level']} — Score: {row['threat_score']}")
                st.caption(f"{row['offset_wells']} wells, {row['offset_permits']} permits nearby")

        st.markdown("---")

        # Detailed risk table
        def color_risk(val):
            colors = {"Critical": "#ff4444", "High": "#ff8800", "Moderate": "#ffcc00", "Low": "#44bb44"}
            return f"background-color: {colors.get(val, '#fff')}; color: black; font-weight: bold"

        st.dataframe(
            risk_df.style.applymap(color_risk, subset=["risk_level"]),
            use_container_width=True, hide_index=True,
        )

        # Priority action items
        critical = risk_df[risk_df["risk_level"].isin(["Critical", "High"])]
        if not critical.empty:
            st.markdown("#### Recommended Actions")
            for _, row in critical.iterrows():
                st.warning(
                    f"**{row['asset_name']}** ({row['county']} Co.) — "
                    f"Threat Score {row['threat_score']}/100. "
                    f"{row['competing_operators']} competing operators with "
                    f"{row['offset_wells']} wells and {row['offset_permits']} permits within {radius} mi. "
                    f"**Action:** Evaluate accelerated development or protective drilling program."
                )

    # ═══════════════════════════════════════════════════════════════
    # TAB 2: Development Acceleration
    # ═══════════════════════════════════════════════════════════════
    with tab2:
        st.subheader("Development Acceleration Decisions")
        st.markdown("Quantify competitive threat level to inform development timing")

        risk_df2 = identify_drainage_risk(mc_assets, wells, permits, radius=2.0)

        # Threat level chart
        fig = px.bar(
            risk_df2, x="asset_name", y="threat_score",
            color="risk_level",
            color_discrete_map={
                "Critical": "#ff4444", "High": "#ff8800",
                "Moderate": "#ffcc00", "Low": "#44bb44",
            },
            labels={"asset_name": "Asset", "threat_score": "Threat Score"},
        )
        fig.add_hline(y=60, line_dash="dash", line_color="red", annotation_text="Critical Threshold")
        fig.add_hline(y=40, line_dash="dash", line_color="orange", annotation_text="High Threshold")
        fig.update_layout(height=400, margin=dict(t=10))
        st.plotly_chart(fig, use_container_width=True)

        # Development timeline intelligence
        st.markdown("#### Competitor Development Timing")
        recent_permits = permits[
            permits["date_filed"] >= (pd.Timestamp.now() - pd.Timedelta(days=90))
        ]
        recent_by_op = recent_permits.groupby("operator").agg(
            permits_90d=("permit_id", "count"),
            counties=("county", "nunique"),
            latest=("date_filed", "max"),
        ).reset_index().sort_values("permits_90d", ascending=False)

        st.dataframe(recent_by_op.head(10), use_container_width=True, hide_index=True)

        # Acceleration recommendations
        st.markdown("#### Acceleration Priority Matrix")
        risk_df2["urgency"] = risk_df2["threat_score"].apply(
            lambda x: "Immediate" if x >= 60 else "Near-term" if x >= 40 else "Monitor" if x >= 20 else "Low"
        )
        risk_df2["net_acres_at_risk"] = risk_df2.apply(
            lambda r: r["net_acres"] if r["threat_score"] >= 40
            else int(r["net_acres"] * r["threat_score"] / 100),
            axis=1,
        )
        display_cols = ["asset_name", "county", "net_acres", "net_acres_at_risk",
                        "threat_score", "urgency", "offset_wells", "offset_permits"]
        st.dataframe(risk_df2[display_cols], use_container_width=True, hide_index=True)

    # ═══════════════════════════════════════════════════════════════
    # TAB 3: Technology Adoption Tracking
    # ═══════════════════════════════════════════════════════════════
    with tab3:
        st.subheader("Technology Adoption Tracking")
        st.markdown("Monitor industry best practices for rapid deployment")

        # Design evolution by quarter
        df = wells.copy()
        df["quarter"] = df["completion_date"].dt.to_period("Q").dt.to_timestamp()
        df["proppant_per_ft"] = df["proppant_lbs"] / df["lateral_length_ft"]
        df["fluid_per_ft"] = df["fluid_bbl"] / df["lateral_length_ft"]
        df["stage_spacing"] = df["lateral_length_ft"] / df["stage_count"]

        # Industry trend vs MC
        mc_wells = df[df["operator"] == "MC Energy Partners"]
        non_mc = df[df["operator"] != "MC Energy Partners"]

        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown("#### Lateral Length: MC vs Industry")
            mc_q = mc_wells.groupby("quarter")["lateral_length_ft"].mean().reset_index()
            mc_q.columns = ["quarter", "MC Energy Partners"]
            ind_q = non_mc.groupby("quarter")["lateral_length_ft"].mean().reset_index()
            ind_q.columns = ["quarter", "Industry Avg"]
            merged = mc_q.merge(ind_q, on="quarter", how="outer").sort_values("quarter")

            fig2 = go.Figure()
            if "MC Energy Partners" in merged.columns and not merged["MC Energy Partners"].isna().all():
                fig2.add_trace(go.Scatter(
                    x=merged["quarter"], y=merged["MC Energy Partners"],
                    name="MC", line=dict(color="#FF0000", width=3),
                ))
            fig2.add_trace(go.Scatter(
                x=merged["quarter"], y=merged["Industry Avg"],
                name="Industry", line=dict(color="#2E86AB", width=2, dash="dash"),
            ))
            fig2.update_layout(height=300, margin=dict(t=10), yaxis_title="Lateral Length (ft)")
            st.plotly_chart(fig2, use_container_width=True)

        with col_r:
            st.markdown("#### Proppant Loading: MC vs Industry")
            mc_q2 = mc_wells.groupby("quarter")["proppant_per_ft"].mean().reset_index()
            mc_q2.columns = ["quarter", "MC Energy Partners"]
            ind_q2 = non_mc.groupby("quarter")["proppant_per_ft"].mean().reset_index()
            ind_q2.columns = ["quarter", "Industry Avg"]
            merged2 = mc_q2.merge(ind_q2, on="quarter", how="outer").sort_values("quarter")

            fig3 = go.Figure()
            if "MC Energy Partners" in merged2.columns and not merged2["MC Energy Partners"].isna().all():
                fig3.add_trace(go.Scatter(
                    x=merged2["quarter"], y=merged2["MC Energy Partners"],
                    name="MC", line=dict(color="#FF0000", width=3),
                ))
            fig3.add_trace(go.Scatter(
                x=merged2["quarter"], y=merged2["Industry Avg"],
                name="Industry", line=dict(color="#2E86AB", width=2, dash="dash"),
            ))
            fig3.update_layout(height=300, margin=dict(t=10), yaxis_title="Proppant/ft (lbs)")
            st.plotly_chart(fig3, use_container_width=True)

        # Best practices table
        st.markdown("#### Top Performers — Completion Design Leaders")
        bench = production_benchmarks(df)
        bench["capital_efficiency"] = (bench["avg_ip30_oil"] / bench["avg_cost_mm"]).round(0).astype(int)
        top_performers = bench.sort_values("capital_efficiency", ascending=False).head(10)
        for col in ["avg_ip30_oil", "avg_ip30_gas", "avg_cum_180", "avg_lateral_ft"]:
            top_performers[col] = top_performers[col].round(0).astype(int)
        st.dataframe(top_performers, use_container_width=True, hide_index=True)

    # ═══════════════════════════════════════════════════════════════
    # TAB 4: M&A Target Identification
    # ═══════════════════════════════════════════════════════════════
    with tab4:
        st.subheader("M&A Target Identification")
        st.markdown("Detect operators with stressed development programs")

        stressed = detect_stressed_operators(wells, permits)

        # Stress level summary
        stress_counts = stressed["stress_level"].value_counts().reset_index()
        stress_counts.columns = ["level", "count"]

        col_l, col_r = st.columns([1, 2])
        with col_l:
            fig4 = px.pie(
                stress_counts, values="count", names="level",
                color="level",
                color_discrete_map={
                    "Healthy": "#44bb44", "Watch": "#ffcc00",
                    "Stressed": "#ff8800", "Critical": "#ff4444",
                },
                title="Operator Stress Distribution",
            )
            fig4.update_layout(height=300, margin=dict(t=30))
            st.plotly_chart(fig4, use_container_width=True)

        with col_r:
            fig5 = px.scatter(
                stressed, x="avg_cost_mm", y="avg_ip30_oil",
                color="stress_level",
                size="well_count",
                hover_data=["operator", "total_permits"],
                color_discrete_map={
                    "Healthy": "#44bb44", "Watch": "#ffcc00",
                    "Stressed": "#ff8800", "Critical": "#ff4444",
                },
                labels={
                    "avg_cost_mm": "Avg Well Cost ($MM)",
                    "avg_ip30_oil": "Avg IP30 Oil (bbl/d)",
                },
                title="Capital Efficiency vs Stress Level",
            )
            fig5.update_layout(height=350, margin=dict(t=30))
            st.plotly_chart(fig5, use_container_width=True)

        # Detailed stress table
        st.markdown("#### Operator Stress Analysis")

        def color_stress(val):
            colors = {
                "Critical": "#ff4444", "Stressed": "#ff8800",
                "Watch": "#ffcc00", "Healthy": "#44bb44",
            }
            return f"background-color: {colors.get(val, '#fff')}; color: black; font-weight: bold"

        display_cols = [
            "operator", "well_count", "avg_ip30_oil", "avg_cost_mm",
            "total_permits", "stress_signals", "stress_level",
            "below_avg_production", "above_avg_cost", "low_permit_activity",
        ]
        available = [c for c in display_cols if c in stressed.columns]
        st.dataframe(
            stressed[available].style.applymap(color_stress, subset=["stress_level"]),
            use_container_width=True, hide_index=True,
        )

        # M&A candidates
        candidates = stressed[stressed["stress_signals"] >= 2].copy()
        if not candidates.empty:
            st.markdown("#### Potential M&A Targets")
            for _, row in candidates.iterrows():
                signals = []
                if row.get("below_avg_production"):
                    signals.append("below-average production")
                if row.get("above_avg_cost"):
                    signals.append("above-average well costs")
                if row.get("low_permit_activity"):
                    signals.append("declining permit activity")
                signal_str = ", ".join(signals)
                st.info(
                    f"**{row['operator']}** — {row['stress_level']} "
                    f"({row['well_count']} wells, Avg IP30: {row['avg_ip30_oil']:.0f} bbl/d, "
                    f"Avg Cost: ${row['avg_cost_mm']:.1f}MM). "
                    f"Stress signals: {signal_str}."
                )
        else:
            st.success("No operators currently showing critical stress signals.")
