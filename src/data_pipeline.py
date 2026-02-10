"""
Unified Data Pipeline

Merges data from all sources (TX RRC, LA SONRIS, Enverus, CSV imports)
into a single normalized schema that feeds the analytics engine.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
CACHE_DIR = DATA_DIR / "cache"
IMPORT_DIR = DATA_DIR / "imports"

# ════════════════════════════════════════════════════════════════════
# Standard schemas the analytics engine expects
# ════════════════════════════════════════════════════════════════════

PERMIT_SCHEMA = {
    "permit_id": "str",
    "date_filed": "datetime64[ns]",
    "operator": "str",
    "county": "str",
    "formation": "str",
    "permit_type": "str",
    "api_number": "str",
    "latitude": "float64",
    "longitude": "float64",
    "planned_lateral_ft": "float64",
    "planned_depth_ft": "float64",
    "status": "str",
    "state": "str",
    "source": "str",
}

WELL_SCHEMA = {
    "well_id": "str",
    "api_number": "str",
    "operator": "str",
    "county": "str",
    "formation": "str",
    "spud_date": "datetime64[ns]",
    "completion_date": "datetime64[ns]",
    "latitude": "float64",
    "longitude": "float64",
    "lateral_length_ft": "float64",
    "true_vertical_depth_ft": "float64",
    "stage_count": "float64",
    "proppant_lbs": "float64",
    "fluid_bbl": "float64",
    "ip30_oil_bpd": "float64",
    "ip30_gas_mcfd": "float64",
    "cum_oil_180d_bbl": "float64",
    "well_cost_mm": "float64",
    "state": "str",
    "source": "str",
}


class DataPipeline:
    """
    Unified data pipeline that ingests from all sources and
    produces clean DataFrames for the analytics engine.
    """

    def __init__(self):
        self._permits_cache: Optional[pd.DataFrame] = None
        self._wells_cache: Optional[pd.DataFrame] = None
        self._sources_log: list = []

    # ────────────────────────────────────────────────────────────────
    # High-level merge methods
    # ────────────────────────────────────────────────────────────────
    def merge_permits(self, *dataframes: pd.DataFrame) -> pd.DataFrame:
        """
        Merge multiple permit DataFrames into a single normalized DataFrame.
        Handles deduplication by API number or permit_id.
        """
        if not dataframes:
            return pd.DataFrame(columns=list(PERMIT_SCHEMA.keys()))

        frames = [df for df in dataframes if df is not None and not df.empty]
        if not frames:
            return pd.DataFrame(columns=list(PERMIT_SCHEMA.keys()))

        combined = pd.concat(frames, ignore_index=True)
        combined = self._normalize_permits(combined)
        combined = self._deduplicate(combined, key_cols=["api_number", "permit_id"])

        logger.info(f"Merged {len(combined)} permits from {len(frames)} sources")
        self._permits_cache = combined
        return combined

    def merge_wells(self, *dataframes: pd.DataFrame) -> pd.DataFrame:
        """
        Merge multiple well DataFrames into a single normalized DataFrame.
        Handles deduplication by API number.
        """
        if not dataframes:
            return pd.DataFrame(columns=list(WELL_SCHEMA.keys()))

        frames = [df for df in dataframes if df is not None and not df.empty]
        if not frames:
            return pd.DataFrame(columns=list(WELL_SCHEMA.keys()))

        combined = pd.concat(frames, ignore_index=True)
        combined = self._normalize_wells(combined)
        combined = self._deduplicate(combined, key_cols=["api_number"])

        logger.info(f"Merged {len(combined)} wells from {len(frames)} sources")
        self._wells_cache = combined
        return combined

    # ────────────────────────────────────────────────────────────────
    # Normalization
    # ────────────────────────────────────────────────────────────────
    def _normalize_permits(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure permit DataFrame matches expected schema."""
        # Ensure required columns exist
        for col, dtype in PERMIT_SCHEMA.items():
            if col not in df.columns:
                df[col] = np.nan

        # Normalize county names
        if "county" in df.columns:
            df["county"] = df["county"].astype(str).str.strip().str.title()

        # Normalize operator names
        if "operator" in df.columns:
            df["operator"] = df["operator"].astype(str).str.strip().str.title()

        # Parse dates
        for date_col in ["date_filed"]:
            if date_col in df.columns:
                df[date_col] = pd.to_datetime(df[date_col], errors="coerce")

        # Convert numerics
        for num_col in ["latitude", "longitude", "planned_lateral_ft", "planned_depth_ft"]:
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

        # Generate permit_id if missing
        mask = df["permit_id"].isna() | (df["permit_id"] == "")
        if mask.any():
            df.loc[mask, "permit_id"] = [
                f"IMP-{i}" for i in range(mask.sum())
            ]

        return df

    def _normalize_wells(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure well DataFrame matches expected schema."""
        for col, dtype in WELL_SCHEMA.items():
            if col not in df.columns:
                df[col] = np.nan

        # Normalize text fields
        for text_col in ["county", "operator", "formation"]:
            if text_col in df.columns:
                df[text_col] = df[text_col].astype(str).str.strip().str.title()

        # Parse dates
        for date_col in ["spud_date", "completion_date"]:
            if date_col in df.columns:
                df[date_col] = pd.to_datetime(df[date_col], errors="coerce")

        # Convert numerics
        num_cols = [
            "latitude", "longitude", "lateral_length_ft", "true_vertical_depth_ft",
            "stage_count", "proppant_lbs", "fluid_bbl",
            "ip30_oil_bpd", "ip30_gas_mcfd", "cum_oil_180d_bbl", "well_cost_mm",
        ]
        for num_col in num_cols:
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

        # Generate well_id if missing
        mask = df["well_id"].isna() | (df["well_id"] == "")
        if mask.any():
            df.loc[mask, "well_id"] = [f"IMP-W-{i}" for i in range(mask.sum())]

        return df

    def _deduplicate(self, df: pd.DataFrame, key_cols: list) -> pd.DataFrame:
        """Remove duplicates, preferring records with more complete data."""
        if df.empty:
            return df

        available_keys = [c for c in key_cols if c in df.columns]
        if not available_keys:
            return df

        # Score rows by completeness (non-null count)
        df["_completeness"] = df.notna().sum(axis=1)
        df = df.sort_values("_completeness", ascending=False)

        # Drop duplicates keeping most complete
        for key in available_keys:
            mask = df[key].notna() & (df[key] != "") & (df[key] != "nan")
            dedup_subset = df[mask].drop_duplicates(subset=[key], keep="first")
            non_key = df[~mask]
            df = pd.concat([dedup_subset, non_key], ignore_index=True)

        df = df.drop(columns=["_completeness"])
        return df

    # ────────────────────────────────────────────────────────────────
    # Load from cached/saved files
    # ────────────────────────────────────────────────────────────────
    def load_cached_data(self) -> tuple:
        """
        Load the most recent cached data files.
        Returns (permits_df, wells_df) or (None, None).
        """
        permits = self._load_latest_cache("permits")
        wells = self._load_latest_cache("wells")
        return permits, wells

    def _load_latest_cache(self, data_type: str) -> Optional[pd.DataFrame]:
        """Find and load the most recent cache file for a data type."""
        patterns = [f"*{data_type}*.csv", f"*{data_type}*.parquet"]
        for subdir in [CACHE_DIR, CACHE_DIR / "texas_rrc", CACHE_DIR / "louisiana_sonris", CACHE_DIR / "enverus"]:
            if not subdir.exists():
                continue
            for pattern in patterns:
                files = sorted(subdir.glob(pattern), key=lambda f: f.stat().st_mtime, reverse=True)
                if files:
                    latest = files[0]
                    logger.info(f"Loading cached {data_type}: {latest}")
                    if latest.suffix == ".parquet":
                        return pd.read_parquet(latest)
                    return pd.read_csv(latest)
        return None

    def save_to_cache(self, df: pd.DataFrame, name: str, fmt: str = "csv"):
        """Save a DataFrame to the cache directory."""
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if fmt == "parquet":
            path = CACHE_DIR / f"{name}_{timestamp}.parquet"
            df.to_parquet(path, index=False)
        else:
            path = CACHE_DIR / f"{name}_{timestamp}.csv"
            df.to_csv(path, index=False)
        logger.info(f"Saved {len(df)} rows to {path}")
        return path

    # ────────────────────────────────────────────────────────────────
    # Validation / QC
    # ────────────────────────────────────────────────────────────────
    def validate_permits(self, df: pd.DataFrame) -> dict:
        """Run quality checks on permit data."""
        report = {
            "total_rows": len(df),
            "null_counts": df.isnull().sum().to_dict(),
            "duplicate_api": df["api_number"].dropna().duplicated().sum() if "api_number" in df.columns else 0,
            "date_range": None,
            "lat_lon_missing": 0,
            "operators": df["operator"].nunique() if "operator" in df.columns else 0,
            "counties": df["county"].nunique() if "county" in df.columns else 0,
        }
        if "date_filed" in df.columns and df["date_filed"].notna().any():
            report["date_range"] = f"{df['date_filed'].min()} to {df['date_filed'].max()}"
        if "latitude" in df.columns:
            report["lat_lon_missing"] = int(df["latitude"].isna().sum())
        return report

    def validate_wells(self, df: pd.DataFrame) -> dict:
        """Run quality checks on well data."""
        report = {
            "total_rows": len(df),
            "null_counts": df.isnull().sum().to_dict(),
            "duplicate_api": df["api_number"].dropna().duplicated().sum() if "api_number" in df.columns else 0,
            "date_range": None,
            "lat_lon_missing": 0,
            "operators": df["operator"].nunique() if "operator" in df.columns else 0,
            "has_production": False,
            "has_completion": False,
        }
        if "completion_date" in df.columns and df["completion_date"].notna().any():
            report["date_range"] = f"{df['completion_date'].min()} to {df['completion_date'].max()}"
        if "latitude" in df.columns:
            report["lat_lon_missing"] = int(df["latitude"].isna().sum())
        if "ip30_oil_bpd" in df.columns:
            report["has_production"] = df["ip30_oil_bpd"].notna().any()
        if "stage_count" in df.columns:
            report["has_completion"] = df["stage_count"].notna().any()
        return report
