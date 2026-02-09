"""
Strategic Market Intelligence System
Main Streamlit Application
"""

import streamlit as st

st.set_page_config(
    page_title="Strategic Market Intelligence System",
    page_icon="🛢️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Shared Data (cached) ────────────────────────────────────────────
from src.data_generator import generate_permits, generate_wells, generate_mc_assets


@st.cache_data
def load_data():
    permits = generate_permits()
    wells = generate_wells()
    mc_assets = generate_mc_assets()
    return permits, wells, mc_assets


permits, wells, mc_assets = load_data()

# Store in session state so pages can access
st.session_state["permits"] = permits
st.session_state["wells"] = wells
st.session_state["mc_assets"] = mc_assets

# ── Navigation ──────────────────────────────────────────────────────
PAGES = {
    "Overview": "pages/1_Overview.py",
    "Permit Activity Dashboard": "pages/2_Permit_Activity.py",
    "Offset Well Analysis": "pages/3_Offset_Wells.py",
    "Spacing Unit Mapping": "pages/4_Spacing_Mapping.py",
    "Completion Design Tracking": "pages/5_Completion_Design.py",
    "Production Benchmarking": "pages/6_Production_Benchmarking.py",
    "Strategic Applications": "pages/7_Strategic_Applications.py",
}

st.sidebar.title("Market Intelligence")
st.sidebar.markdown("---")
selection = st.sidebar.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")

# ── Page Router ─────────────────────────────────────────────────────
if selection == "Overview":
    from pages import overview
    overview.render(permits, wells, mc_assets)
elif selection == "Permit Activity Dashboard":
    from pages import permit_activity
    permit_activity.render(permits)
elif selection == "Offset Well Analysis":
    from pages import offset_wells
    offset_wells.render(permits, wells, mc_assets)
elif selection == "Spacing Unit Mapping":
    from pages import spacing_mapping
    spacing_mapping.render(permits, wells, mc_assets)
elif selection == "Completion Design Tracking":
    from pages import completion_design
    completion_design.render(wells)
elif selection == "Production Benchmarking":
    from pages import production_benchmarking
    production_benchmarking.render(wells)
elif selection == "Strategic Applications":
    from pages import strategic_applications
    strategic_applications.render(permits, wells, mc_assets)

# ── Sidebar footer ──────────────────────────────────────────────────
st.sidebar.markdown("---")
st.sidebar.caption("Strategic Market Intelligence System v1.0")
st.sidebar.caption("Data refreshed: Feb 2026 (synthetic demo)")
