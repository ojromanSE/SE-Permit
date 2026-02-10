"""
Enverus / Well Database Data Loader

Supports:
  1. CSV/Excel file imports from Enverus exports
  2. Enverus API integration (requires API key)
  3. Generic well database imports (IHS, DrillingInfo legacy format)

Enverus export formats typically include:
  - Well Header exports (CSV)
  - Completion reports (CSV/XLSX)
  - Production exports (CSV)
  - Frac Focus data (CSV)
"""

import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

IMPORT_DIR = Path(__file__).parent.parent.parent / "data" / "imports"
IMPORT_DIR.mkdir(parents=True, exist_ok=True)

CACHE_DIR = Path(__file__).parent.parent.parent / "data" / "cache" / "enverus"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


# ════════════════════════════════════════════════════════════════════
# Column mapping profiles for different export formats
# ════════════════════════════════════════════════════════════════════

ENVERUS_WELL_HEADER_MAP = {
    # Enverus well header export columns -> standard schema
    "API/UWI": "api_number",
    "API 14": "api_number",
    "API Number": "api_number",
    "API": "api_number",
    "Operator (Current)": "operator",
    "Operator Name": "operator",
    "Operator": "operator",
    "Well Name": "lease_name",
    "Well Number": "well_number",
    "Well #": "well_number",
    "County/Parish": "county",
    "County": "county",
    "Parish": "county",
    "State": "state",
    "Basin": "basin",
    "Play": "play",
    "Formation": "formation",
    "Landing Zone": "formation",
    "Target Formation": "formation",
    "Spud Date": "spud_date",
    "Completion Date": "completion_date",
    "First Prod Date": "first_prod_date",
    "Permit Date": "date_filed",
    "Permit Number": "permit_id",
    "Permit #": "permit_id",
    "Permit Approved Date": "date_approved",
    "Well Status": "status",
    "Well Type": "well_type",
    "Drill Type": "permit_type",
    "Surface Latitude": "latitude",
    "Latitude": "latitude",
    "Surface Lat": "latitude",
    "Surface Longitude": "longitude",
    "Longitude": "longitude",
    "Surface Long": "longitude",
    "BH Latitude": "bh_latitude",
    "BH Longitude": "bh_longitude",
    "Total Depth (ft)": "true_vertical_depth_ft",
    "Total Depth": "true_vertical_depth_ft",
    "TVD (ft)": "true_vertical_depth_ft",
    "TVD": "true_vertical_depth_ft",
    "Lateral Length (ft)": "lateral_length_ft",
    "Lateral Length": "lateral_length_ft",
    "Perf Lateral Length": "lateral_length_ft",
}

ENVERUS_COMPLETION_MAP = {
    "API/UWI": "api_number",
    "API 14": "api_number",
    "Operator": "operator",
    "Well Name": "lease_name",
    "County": "county",
    "State": "state",
    "Formation": "formation",
    "Completion Date": "completion_date",
    "Lateral Length (ft)": "lateral_length_ft",
    "Lateral Length": "lateral_length_ft",
    "Number of Stages": "stage_count",
    "Stages": "stage_count",
    "Total Proppant (lbs)": "proppant_lbs",
    "Proppant (lbs)": "proppant_lbs",
    "Total Proppant": "proppant_lbs",
    "Total Fluid (bbls)": "fluid_bbl",
    "Fluid (bbls)": "fluid_bbl",
    "Total Fluid": "fluid_bbl",
    "Cluster Count": "cluster_count",
    "Clusters": "cluster_count",
    "Cluster Spacing (ft)": "cluster_spacing_ft",
    "Stage Spacing (ft)": "stage_spacing_ft",
    "Max Treating Pressure (psi)": "max_treat_pressure_psi",
    "Avg Treating Pressure (psi)": "avg_treat_pressure_psi",
    "Max Rate (bpm)": "max_rate_bpm",
}

ENVERUS_PRODUCTION_MAP = {
    "API/UWI": "api_number",
    "API 14": "api_number",
    "Operator": "operator",
    "Well Name": "lease_name",
    "County": "county",
    "State": "state",
    "Formation": "formation",
    "Production Date": "prod_date",
    "Date": "prod_date",
    "Oil (bbls)": "oil_bbl",
    "Oil": "oil_bbl",
    "Monthly Oil": "oil_bbl",
    "Gas (mcf)": "gas_mcf",
    "Gas": "gas_mcf",
    "Monthly Gas": "gas_mcf",
    "Water (bbls)": "water_bbl",
    "Water": "water_bbl",
    "Days On": "days_on",
    "Producing Days": "days_on",
    "Cum Oil (bbls)": "cum_oil_bbl",
    "Cum Gas (mcf)": "cum_gas_mcf",
    "GOR": "gor",
    "IP30 Oil (bbl/d)": "ip30_oil_bpd",
    "IP30 Gas (mcf/d)": "ip30_gas_mcfd",
    "Peak Oil (bbl/d)": "peak_oil_bpd",
    "Peak Gas (mcf/d)": "peak_gas_mcfd",
    "Cum 180 Oil (bbls)": "cum_oil_180d_bbl",
    "EUR Oil (Mbbls)": "eur_oil_mbbl",
    "EUR Gas (MMcf)": "eur_gas_mmcf",
}

# IHS / DrillingInfo legacy format (pre-Enverus merger)
IHS_WELL_MAP = {
    "UWI": "api_number",
    "OPERATOR": "operator",
    "CURRENT_OPERATOR": "operator",
    "WELL_NAME": "lease_name",
    "COUNTY": "county",
    "PROVINCE_STATE": "state",
    "POOL": "formation",
    "FORMATION": "formation",
    "SPUD_DATE": "spud_date",
    "COMPLETION_DATE": "completion_date",
    "SURFACE_LATITUDE": "latitude",
    "SURFACE_LONGITUDE": "longitude",
    "TOTAL_DEPTH": "true_vertical_depth_ft",
    "LATERAL_LENGTH": "lateral_length_ft",
    "CURRENT_STATUS": "status",
}


class EnverusLoader:
    """Load and normalize data from Enverus exports and API."""

    def __init__(self, api_key: str = None):
        """
        Args:
            api_key: Enverus API key. If None, only file imports are available.
        """
        self.api_key = api_key or os.environ.get("ENVERUS_API_KEY")
        self._api_base = "https://api.enverus.com/v3"

    # ────────────────────────────────────────────────────────────────
    # File Import Methods
    # ────────────────────────────────────────────────────────────────
    def load_file(
        self,
        file_path: Union[str, Path],
        data_type: str = "auto",
        column_map: dict = None,
    ) -> pd.DataFrame:
        """
        Load a CSV or Excel file and normalize columns.

        Args:
            file_path: Path to CSV or Excel file.
            data_type: One of "well_header", "completion", "production", "auto".
            column_map: Custom column mapping dict. Overrides auto-detection.
        """
        file_path = Path(file_path)
        logger.info(f"Loading file: {file_path} (type={data_type})")

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Read file
        if file_path.suffix.lower() in (".xlsx", ".xls"):
            df = pd.read_excel(file_path)
        elif file_path.suffix.lower() == ".csv":
            df = self._read_csv_flexible(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_path.suffix}")

        logger.info(f"Loaded {len(df)} rows, {len(df.columns)} columns")

        # Determine column mapping
        if column_map:
            mapping = column_map
        elif data_type == "auto":
            mapping, data_type = self._auto_detect_format(df)
        elif data_type == "well_header":
            mapping = ENVERUS_WELL_HEADER_MAP
        elif data_type == "completion":
            mapping = ENVERUS_COMPLETION_MAP
        elif data_type == "production":
            mapping = ENVERUS_PRODUCTION_MAP
        else:
            mapping = ENVERUS_WELL_HEADER_MAP

        # Apply mapping
        df = self._apply_column_map(df, mapping)
        df["source"] = "Enverus"
        df["import_file"] = file_path.name
        df["import_date"] = datetime.now().isoformat()

        logger.info(f"Normalized to {len(df.columns)} columns (type={data_type})")
        return df

    def _read_csv_flexible(self, file_path: Path) -> pd.DataFrame:
        """Try multiple encodings and delimiters."""
        for encoding in ["utf-8", "latin-1", "cp1252"]:
            for sep in [",", "\t", "|"]:
                try:
                    df = pd.read_csv(file_path, encoding=encoding, sep=sep, low_memory=False)
                    if len(df.columns) > 1:
                        return df
                except Exception:
                    continue
        raise ValueError(f"Could not parse CSV: {file_path}")

    def _auto_detect_format(self, df: pd.DataFrame) -> tuple:
        """Auto-detect the export format based on column names."""
        cols = set(c.lower() for c in df.columns)

        # Check for production indicators
        prod_keywords = {"oil", "gas", "production date", "monthly oil", "cum oil"}
        if len(prod_keywords & cols) >= 2:
            return ENVERUS_PRODUCTION_MAP, "production"

        # Check for completion indicators
        comp_keywords = {"stages", "proppant", "number of stages", "total proppant", "fluid"}
        if len(comp_keywords & cols) >= 2:
            return ENVERUS_COMPLETION_MAP, "completion"

        # Check for IHS format
        ihs_keywords = {"uwi", "current_operator", "province_state"}
        if len(ihs_keywords & cols) >= 2:
            return IHS_WELL_MAP, "well_header"

        # Default to well header
        return ENVERUS_WELL_HEADER_MAP, "well_header"

    def _apply_column_map(self, df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
        """Apply column mapping, keeping unmapped columns."""
        rename = {}
        for src, dst in mapping.items():
            # Case-insensitive matching
            for col in df.columns:
                if col.lower() == src.lower() or col == src:
                    rename[col] = dst
                    break
        return df.rename(columns=rename)

    def load_well_headers(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """Load Enverus well header export."""
        return self.load_file(file_path, data_type="well_header")

    def load_completions(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """Load Enverus completion export."""
        return self.load_file(file_path, data_type="completion")

    def load_production(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """Load Enverus production export."""
        return self.load_file(file_path, data_type="production")

    # ────────────────────────────────────────────────────────────────
    # Enverus API Methods
    # ────────────────────────────────────────────────────────────────
    def _api_headers(self) -> dict:
        if not self.api_key:
            raise ValueError("Enverus API key required. Set ENVERUS_API_KEY env var.")
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def api_query_wells(
        self,
        basin: str = None,
        county: str = None,
        state: str = None,
        operator: str = None,
        formation: str = None,
        start_date: str = None,
        limit: int = 1000,
    ) -> pd.DataFrame:
        """
        Query wells via the Enverus API.

        Args:
            basin: Basin name (e.g. "PERMIAN")
            county: County name
            state: State abbreviation (e.g. "TX")
            operator: Operator name
            formation: Formation/landing zone
            start_date: ISO date string for minimum completion date
            limit: Max records to return
        """
        if not self.api_key:
            logger.warning("No Enverus API key set. Use file imports instead.")
            return pd.DataFrame()

        import requests

        filters = []
        if basin:
            filters.append(f'Basin eq "{basin}"')
        if county:
            filters.append(f'County eq "{county}"')
        if state:
            filters.append(f'State eq "{state}"')
        if operator:
            filters.append(f'contains(Operator, "{operator}")')
        if formation:
            filters.append(f'contains(Formation, "{formation}")')
        if start_date:
            filters.append(f'CompletionDate ge {start_date}')

        params = {
            "$filter": " and ".join(filters) if filters else None,
            "$top": limit,
            "$orderby": "CompletionDate desc",
        }
        params = {k: v for k, v in params.items() if v is not None}

        try:
            resp = requests.get(
                f"{self._api_base}/wells",
                headers=self._api_headers(),
                params=params,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            df = pd.DataFrame(data.get("value", data))
            df["source"] = "Enverus_API"
            return self._apply_column_map(df, ENVERUS_WELL_HEADER_MAP)
        except Exception as e:
            logger.error(f"Enverus API query failed: {e}")
            return pd.DataFrame()

    def api_query_completions(
        self,
        api_numbers: list = None,
        county: str = None,
        state: str = None,
        limit: int = 1000,
    ) -> pd.DataFrame:
        """Query completion data via the Enverus API."""
        if not self.api_key:
            return pd.DataFrame()

        import requests

        filters = []
        if api_numbers:
            api_list = ",".join(f'"{a}"' for a in api_numbers)
            filters.append(f"API in ({api_list})")
        if county:
            filters.append(f'County eq "{county}"')
        if state:
            filters.append(f'State eq "{state}"')

        params = {
            "$filter": " and ".join(filters) if filters else None,
            "$top": limit,
        }
        params = {k: v for k, v in params.items() if v is not None}

        try:
            resp = requests.get(
                f"{self._api_base}/completions",
                headers=self._api_headers(),
                params=params,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            df = pd.DataFrame(data.get("value", data))
            df["source"] = "Enverus_API"
            return self._apply_column_map(df, ENVERUS_COMPLETION_MAP)
        except Exception as e:
            logger.error(f"Enverus API completion query failed: {e}")
            return pd.DataFrame()

    def api_query_production(
        self,
        api_numbers: list = None,
        county: str = None,
        state: str = None,
        months: int = 24,
        limit: int = 5000,
    ) -> pd.DataFrame:
        """Query production data via the Enverus API."""
        if not self.api_key:
            return pd.DataFrame()

        import requests

        filters = []
        if api_numbers:
            api_list = ",".join(f'"{a}"' for a in api_numbers)
            filters.append(f"API in ({api_list})")
        if county:
            filters.append(f'County eq "{county}"')
        if state:
            filters.append(f'State eq "{state}"')

        params = {
            "$filter": " and ".join(filters) if filters else None,
            "$top": limit,
        }
        params = {k: v for k, v in params.items() if v is not None}

        try:
            resp = requests.get(
                f"{self._api_base}/production",
                headers=self._api_headers(),
                params=params,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            df = pd.DataFrame(data.get("value", data))
            df["source"] = "Enverus_API"
            return self._apply_column_map(df, ENVERUS_PRODUCTION_MAP)
        except Exception as e:
            logger.error(f"Enverus API production query failed: {e}")
            return pd.DataFrame()

    # ────────────────────────────────────────────────────────────────
    # Scan import directory for files
    # ────────────────────────────────────────────────────────────────
    def scan_import_directory(self) -> list:
        """List available files in the import directory."""
        files = []
        for ext in ["*.csv", "*.xlsx", "*.xls"]:
            files.extend(IMPORT_DIR.glob(ext))
        return sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)

    def load_all_imports(self) -> dict:
        """Load all files from the import directory, categorized by type."""
        results = {"well_header": [], "completion": [], "production": []}
        for filepath in self.scan_import_directory():
            try:
                df = self.load_file(filepath, data_type="auto")
                # Determine which bucket
                if "stage_count" in df.columns or "proppant_lbs" in df.columns:
                    results["completion"].append(df)
                elif "oil_bbl" in df.columns or "prod_date" in df.columns:
                    results["production"].append(df)
                else:
                    results["well_header"].append(df)
                logger.info(f"Loaded {filepath.name}: {len(df)} rows")
            except Exception as e:
                logger.warning(f"Failed to load {filepath.name}: {e}")
        return results
