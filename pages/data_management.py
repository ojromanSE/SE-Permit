"""Data Management page — scraping, imports, and pipeline control."""

import os
import time
import logging
from pathlib import Path
from datetime import datetime

import streamlit as st
import pandas as pd

from src.scrapers.texas_rrc import TexasRRCScraper, TX_COUNTY_CODES
from src.scrapers.louisiana_sonris import LouisianaSonrisScraper, LA_PARISH_CODES
from src.scrapers.enverus_loader import EnverusLoader, IMPORT_DIR
from src.data_pipeline import DataPipeline
from src.data_generator import generate_permits, generate_wells, generate_mc_assets

logger = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).parent.parent / "data" / "cache"


def render(permits: pd.DataFrame, wells: pd.DataFrame, mc_assets: pd.DataFrame):
    st.title("Data Management")
    st.markdown("Ingest data from state regulators, Enverus, or file uploads")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Texas RRC Scraper",
        "Louisiana SONRIS Scraper",
        "Enverus / File Import",
        "Data Pipeline Status",
        "MC Asset Configuration",
    ])

    # ═══════════════════════════════════════════════════════════════
    # TAB 1: Texas RRC
    # ═══════════════════════════════════════════════════════════════
    with tab1:
        st.subheader("Texas Railroad Commission — Permit & Well Scraper")
        st.markdown(
            "Scrapes public data from the [RRC Online System]"
            "(https://www.rrc.texas.gov/oil-and-gas/). "
            "Rate-limited to respect server resources."
        )

        col1, col2 = st.columns(2)
        with col1:
            tx_counties = st.multiselect(
                "Counties to Scrape",
                sorted(TX_COUNTY_CODES.keys()),
                default=["MIDLAND", "MARTIN", "HOWARD", "REEVES"],
                key="tx_counties",
            )
        with col2:
            tx_days = st.slider("Days of History", 30, 365, 90, key="tx_days")

        tx_col1, tx_col2, tx_col3 = st.columns(3)
        with tx_col1:
            scrape_permits = st.checkbox("Scrape Permits", value=True, key="tx_permits")
        with tx_col2:
            scrape_completions = st.checkbox("Scrape Completions", value=True, key="tx_comp")
        with tx_col3:
            tx_rate = st.number_input("Rate Limit (sec)", 1.0, 10.0, 2.0, key="tx_rate")

        if st.button("Run Texas RRC Scraper", type="primary", key="run_tx"):
            scraper = TexasRRCScraper(rate_limit=tx_rate)

            with st.status("Scraping Texas RRC...", expanded=True) as status:
                results = {}

                if scrape_permits:
                    st.write(f"Scraping permits for {len(tx_counties)} counties...")
                    try:
                        permit_df = scraper.scrape_permian_permits(
                            days_back=tx_days, counties=tx_counties
                        )
                        results["permits"] = permit_df
                        st.write(f"Found {len(permit_df)} permits")
                    except Exception as e:
                        st.error(f"Permit scrape error: {e}")
                        results["permits"] = pd.DataFrame()

                if scrape_completions:
                    st.write(f"Scraping completions for {len(tx_counties)} counties...")
                    try:
                        comp_df = scraper.scrape_permian_completions(
                            days_back=tx_days * 2, counties=tx_counties
                        )
                        results["completions"] = comp_df
                        st.write(f"Found {len(comp_df)} completions")
                    except Exception as e:
                        st.error(f"Completion scrape error: {e}")
                        results["completions"] = pd.DataFrame()

                status.update(label="Texas RRC scrape complete!", state="complete")

            # Show results
            for key, df in results.items():
                if not df.empty:
                    st.success(f"TX {key}: {len(df)} records scraped")
                    with st.expander(f"Preview TX {key} ({len(df)} rows)"):
                        st.dataframe(df.head(50), use_container_width=True, hide_index=True)
                    st.session_state[f"tx_{key}"] = df

        # Download cached data
        st.markdown("---")
        st.markdown("#### Download RRC Bulk Data Files")
        if st.button("Download RRC Permit Master File", key="dl_rrc"):
            with st.spinner("Downloading..."):
                scraper = TexasRRCScraper()
                path = scraper.download_permit_master_file()
                if path:
                    st.success(f"Downloaded to {path}")
                else:
                    st.warning("Download failed — file may not be available. Try manual download from RRC website.")

    # ═══════════════════════════════════════════════════════════════
    # TAB 2: Louisiana SONRIS
    # ═══════════════════════════════════════════════════════════════
    with tab2:
        st.subheader("Louisiana SONRIS — Well & Permit Scraper")
        st.markdown(
            "Scrapes public data from [SONRIS]"
            "(https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_wellinfo1). "
            "Rate-limited to respect server resources."
        )

        col1, col2 = st.columns(2)
        with col1:
            la_parishes = st.multiselect(
                "Parishes to Scrape",
                sorted(LA_PARISH_CODES.keys()),
                default=["CADDO", "DESOTO", "BOSSIER", "SABINE"],
                key="la_parishes",
            )
        with col2:
            la_days = st.slider("Days of History", 30, 365, 90, key="la_days")

        la_col1, la_col2 = st.columns(2)
        with la_col1:
            la_permits_check = st.checkbox("Scrape Permits", value=True, key="la_permits")
        with la_col2:
            la_rate = st.number_input("Rate Limit (sec)", 1.0, 10.0, 2.0, key="la_rate")

        if st.button("Run Louisiana SONRIS Scraper", type="primary", key="run_la"):
            scraper = LouisianaSonrisScraper(rate_limit=la_rate)

            with st.status("Scraping Louisiana SONRIS...", expanded=True) as status:
                if la_permits_check:
                    st.write(f"Scraping permits for {len(la_parishes)} parishes...")
                    try:
                        la_df = scraper.scrape_all_parishes(
                            days_back=la_days, parishes=la_parishes
                        )
                        st.write(f"Found {len(la_df)} permits")
                        st.session_state["la_permits"] = la_df
                    except Exception as e:
                        st.error(f"LA scrape error: {e}")

                status.update(label="Louisiana SONRIS scrape complete!", state="complete")

            if "la_permits" in st.session_state and not st.session_state["la_permits"].empty:
                st.success(f"LA permits: {len(st.session_state['la_permits'])} records")
                with st.expander("Preview LA permits"):
                    st.dataframe(
                        st.session_state["la_permits"].head(50),
                        use_container_width=True, hide_index=True,
                    )

        # Well detail lookup
        st.markdown("---")
        st.markdown("#### Individual Well Lookup")
        serial = st.text_input("SONRIS Well Serial Number", key="la_serial")
        if serial and st.button("Look Up Well", key="la_lookup"):
            with st.spinner("Fetching well detail..."):
                scraper = LouisianaSonrisScraper()
                detail = scraper.scrape_well_detail(serial)
                if detail:
                    st.json(detail)
                else:
                    st.warning("No data returned for that serial number.")

    # ═══════════════════════════════════════════════════════════════
    # TAB 3: Enverus / File Import
    # ═══════════════════════════════════════════════════════════════
    with tab3:
        st.subheader("Enverus & File Import")

        # File upload
        st.markdown("#### Upload Data Files")
        st.markdown(
            "Upload CSV or Excel exports from **Enverus**, **IHS**, **DrillingInfo**, "
            "or any well database. Column names are auto-mapped."
        )

        uploaded_files = st.file_uploader(
            "Choose CSV or Excel files",
            type=["csv", "xlsx", "xls"],
            accept_multiple_files=True,
            key="file_upload",
        )

        if uploaded_files:
            data_type = st.selectbox(
                "Data Type (or auto-detect)",
                ["auto", "well_header", "completion", "production"],
                key="import_type",
            )

            if st.button("Process Uploaded Files", type="primary", key="process_upload"):
                loader = EnverusLoader()

                for uploaded_file in uploaded_files:
                    # Save to import directory
                    save_path = IMPORT_DIR / uploaded_file.name
                    save_path.write_bytes(uploaded_file.getvalue())
                    st.write(f"Saved: {uploaded_file.name}")

                    try:
                        df = loader.load_file(save_path, data_type=data_type)
                        st.success(f"**{uploaded_file.name}**: {len(df)} rows, {len(df.columns)} columns")

                        # Show column mapping
                        with st.expander(f"Column mapping — {uploaded_file.name}"):
                            st.write("**Mapped columns:**", list(df.columns))

                        with st.expander(f"Data preview — {uploaded_file.name}"):
                            st.dataframe(df.head(30), use_container_width=True, hide_index=True)

                        # Store in session
                        key = f"import_{uploaded_file.name}"
                        st.session_state[key] = df

                    except Exception as e:
                        st.error(f"Failed to process {uploaded_file.name}: {e}")

        # Enverus API
        st.markdown("---")
        st.markdown("#### Enverus API Connection")

        api_key = st.text_input(
            "Enverus API Key",
            type="password",
            value=os.environ.get("ENVERUS_API_KEY", ""),
            key="enverus_key",
        )

        if api_key:
            acol1, acol2, acol3 = st.columns(3)
            with acol1:
                api_state = st.selectbox("State", ["TX", "LA", "NM"], key="api_state")
            with acol2:
                api_county = st.text_input("County", key="api_county")
            with acol3:
                api_operator = st.text_input("Operator", key="api_operator")

            if st.button("Query Enverus API", type="primary", key="query_env"):
                loader = EnverusLoader(api_key=api_key)
                with st.spinner("Querying Enverus API..."):
                    try:
                        df = loader.api_query_wells(
                            state=api_state,
                            county=api_county or None,
                            operator=api_operator or None,
                        )
                        if not df.empty:
                            st.success(f"Returned {len(df)} wells")
                            st.dataframe(df.head(50), use_container_width=True, hide_index=True)
                            st.session_state["enverus_wells"] = df
                        else:
                            st.warning("No results returned.")
                    except Exception as e:
                        st.error(f"API query failed: {e}")

        # Existing files in import dir
        st.markdown("---")
        st.markdown("#### Previously Imported Files")
        loader = EnverusLoader()
        existing_files = loader.scan_import_directory()
        if existing_files:
            for f in existing_files[:20]:
                size_kb = f.stat().st_size / 1024
                mod_time = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                st.caption(f"{f.name} — {size_kb:.0f} KB — modified {mod_time}")
        else:
            st.info("No files in the import directory yet. Upload files above or place them in `data/imports/`.")

    # ═══════════════════════════════════════════════════════════════
    # TAB 4: Data Pipeline Status
    # ═══════════════════════════════════════════════════════════════
    with tab4:
        st.subheader("Data Pipeline Status")

        pipeline = DataPipeline()

        # Current data sources
        st.markdown("#### Active Data Sources")

        sources = {
            "Synthetic Demo Data": {"permits": len(permits), "wells": len(wells)},
        }

        # Check session state for scraped/imported data
        for key in st.session_state:
            if key.startswith("tx_") and isinstance(st.session_state[key], pd.DataFrame):
                sources[f"TX RRC: {key}"] = {"rows": len(st.session_state[key])}
            elif key.startswith("la_") and isinstance(st.session_state[key], pd.DataFrame):
                sources[f"LA SONRIS: {key}"] = {"rows": len(st.session_state[key])}
            elif key.startswith("import_") and isinstance(st.session_state[key], pd.DataFrame):
                sources[f"Import: {key.replace('import_', '')}"] = {"rows": len(st.session_state[key])}
            elif key == "enverus_wells" and isinstance(st.session_state[key], pd.DataFrame):
                sources["Enverus API"] = {"rows": len(st.session_state[key])}

        for name, info in sources.items():
            st.write(f"- **{name}**: {info}")

        # Merge controls
        st.markdown("---")
        st.markdown("#### Merge Data Sources")
        st.markdown(
            "Combine scraped and imported data with the synthetic demo data. "
            "The merged dataset will replace the active data across all dashboards."
        )

        if st.button("Merge All Available Data", type="primary", key="merge_all"):
            permit_frames = [permits]
            well_frames = [wells]

            for key, val in st.session_state.items():
                if not isinstance(val, pd.DataFrame) or val.empty:
                    continue
                if "permit" in key.lower():
                    permit_frames.append(val)
                elif "well" in key.lower() or "completion" in key.lower():
                    well_frames.append(val)
                elif key.startswith("import_"):
                    # Auto-detect
                    if "stage_count" in val.columns or "proppant_lbs" in val.columns:
                        well_frames.append(val)
                    else:
                        permit_frames.append(val)

            merged_permits = pipeline.merge_permits(*permit_frames)
            merged_wells = pipeline.merge_wells(*well_frames)

            st.session_state["permits"] = merged_permits
            st.session_state["wells"] = merged_wells

            st.success(
                f"Merged: {len(merged_permits)} permits, {len(merged_wells)} wells"
            )

            # Validation reports
            col_l, col_r = st.columns(2)
            with col_l:
                st.markdown("**Permit Data Quality**")
                st.json(pipeline.validate_permits(merged_permits))
            with col_r:
                st.markdown("**Well Data Quality**")
                st.json(pipeline.validate_wells(merged_wells))

            # Cache
            pipeline.save_to_cache(merged_permits, "merged_permits")
            pipeline.save_to_cache(merged_wells, "merged_wells")
            st.info("Merged data saved to cache.")

        # Cache status
        st.markdown("---")
        st.markdown("#### Cached Data Files")
        cache_dirs = [
            CACHE_DIR,
            CACHE_DIR / "texas_rrc",
            CACHE_DIR / "louisiana_sonris",
            CACHE_DIR / "enverus",
        ]
        found_cache = False
        for cache_dir in cache_dirs:
            if cache_dir.exists():
                for f in sorted(cache_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                    if f.suffix in (".csv", ".parquet"):
                        size_kb = f.stat().st_size / 1024
                        mod = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                        st.caption(f"{f.relative_to(CACHE_DIR.parent)} — {size_kb:.0f} KB — {mod}")
                        found_cache = True
        if not found_cache:
            st.info("No cached files yet. Run a scraper or merge to generate cache files.")

    # ═══════════════════════════════════════════════════════════════
    # TAB 5: MC Asset Configuration
    # ═══════════════════════════════════════════════════════════════
    with tab5:
        st.subheader("MC Asset Configuration")
        st.markdown("Edit the MC Energy Partners asset positions used for offset analysis.")

        st.dataframe(mc_assets, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.markdown("#### Upload Updated Asset Positions")
        st.markdown("Upload a CSV with columns: `asset_name, county, net_acres, formation, latitude, longitude`")

        asset_file = st.file_uploader("Upload MC Assets CSV", type=["csv"], key="mc_upload")
        if asset_file:
            try:
                new_assets = pd.read_csv(asset_file)
                required = {"asset_name", "latitude", "longitude"}
                if required.issubset(set(new_assets.columns)):
                    st.success(f"Loaded {len(new_assets)} assets")
                    st.dataframe(new_assets, use_container_width=True, hide_index=True)
                    if st.button("Apply New Asset Positions", key="apply_assets"):
                        st.session_state["mc_assets"] = new_assets
                        st.success("Asset positions updated! Navigate to other pages to see the effect.")
                else:
                    st.error(f"Missing required columns: {required - set(new_assets.columns)}")
            except Exception as e:
                st.error(f"Failed to load: {e}")

        # Manual add
        st.markdown("---")
        st.markdown("#### Add Asset Manually")
        with st.form("add_asset"):
            ac1, ac2 = st.columns(2)
            with ac1:
                new_name = st.text_input("Asset Name")
                new_county = st.text_input("County")
                new_acres = st.number_input("Net Acres", 0, 50000, 1000)
            with ac2:
                new_formation = st.text_input("Formation")
                new_lat = st.number_input("Latitude", 25.0, 37.0, 31.9, format="%.6f")
                new_lon = st.number_input("Longitude", -110.0, -93.0, -102.0, format="%.6f")

            if st.form_submit_button("Add Asset"):
                if new_name and new_county:
                    new_row = pd.DataFrame([{
                        "asset_name": new_name,
                        "county": new_county,
                        "net_acres": new_acres,
                        "formation": new_formation,
                        "latitude": new_lat,
                        "longitude": new_lon,
                    }])
                    updated = pd.concat([mc_assets, new_row], ignore_index=True)
                    st.session_state["mc_assets"] = updated
                    st.success(f"Added {new_name}. Total assets: {len(updated)}")
                else:
                    st.warning("Asset name and county are required.")
