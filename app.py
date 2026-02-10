"""
Strategic Market Intelligence System
Main Streamlit Application
"""

import streamlit as st
import pandas as pd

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

# Initialize session state (allow overrides from Data Management page)
if "permits" not in st.session_state:
    st.session_state["permits"] = permits
if "wells" not in st.session_state:
    st.session_state["wells"] = wells
if "mc_assets" not in st.session_state:
    st.session_state["mc_assets"] = mc_assets

# Use session state (may have been updated by merges/imports)
active_permits = st.session_state["permits"]
active_wells = st.session_state["wells"]
active_mc = st.session_state["mc_assets"]

# ── Navigation ──────────────────────────────────────────────────────
PAGES = [
    "Overview",
    "Permit Activity Dashboard",
    "Offset Well Analysis",
    "Spacing Unit Mapping",
    "Completion Design Tracking",
    "Production Benchmarking",
    "Strategic Applications",
    "Data Management",
]

st.sidebar.title("Market Intelligence")
st.sidebar.markdown("---")
selection = st.sidebar.radio("Navigate", PAGES, label_visibility="collapsed")

# ── Page Router ─────────────────────────────────────────────────────
if selection == "Overview":
    from pages import overview
    overview.render(active_permits, active_wells, active_mc)
elif selection == "Permit Activity Dashboard":
    from pages import permit_activity
    permit_activity.render(active_permits)
elif selection == "Offset Well Analysis":
    from pages import offset_wells
    offset_wells.render(active_permits, active_wells, active_mc)
elif selection == "Spacing Unit Mapping":
    from pages import spacing_mapping
    spacing_mapping.render(active_permits, active_wells, active_mc)
elif selection == "Completion Design Tracking":
    from pages import completion_design
    completion_design.render(active_wells)
elif selection == "Production Benchmarking":
    from pages import production_benchmarking
    production_benchmarking.render(active_wells)
elif selection == "Strategic Applications":
    from pages import strategic_applications
    strategic_applications.render(active_permits, active_wells, active_mc)
elif selection == "Data Management":
    from pages import data_management
    data_management.render(active_permits, active_wells, active_mc)

# ── Sidebar footer ──────────────────────────────────────────────────
st.sidebar.markdown("---")
st.sidebar.caption("Strategic Market Intelligence System v1.1")
src_count = sum(1 for k in st.session_state if isinstance(st.session_state.get(k), pd.DataFrame) and k.startswith(("tx_", "la_", "import_", "enverus_")))
if src_count > 0:
    st.sidebar.caption(f"Live data: {src_count} external source(s) loaded")
else:
    st.sidebar.caption("Data: synthetic demo (go to Data Management to connect live sources)")
