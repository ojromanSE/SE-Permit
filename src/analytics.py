"""
Core analytics engine for the Strategic Market Intelligence System.
Provides offset detection, operator pattern recognition, threat scoring, and more.
"""

import pandas as pd
import numpy as np
from math import radians, cos, sin, asin, sqrt


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in miles between two lat/lon points."""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * 3958.8 * asin(sqrt(a))


def find_offset_wells(
    asset_lat: float,
    asset_lon: float,
    wells_df: pd.DataFrame,
    radius_miles: float = 2.0,
) -> pd.DataFrame:
    """Return wells within `radius_miles` of an asset location."""
    dists = wells_df.apply(
        lambda r: haversine_miles(asset_lat, asset_lon, r["latitude"], r["longitude"]),
        axis=1,
    )
    mask = dists <= radius_miles
    result = wells_df.loc[mask].copy()
    result["distance_mi"] = dists[mask].round(2)
    return result.sort_values("distance_mi")


def find_offset_permits(
    asset_lat: float,
    asset_lon: float,
    permits_df: pd.DataFrame,
    radius_miles: float = 2.0,
) -> pd.DataFrame:
    """Return permits within `radius_miles` of an asset location."""
    dists = permits_df.apply(
        lambda r: haversine_miles(asset_lat, asset_lon, r["latitude"], r["longitude"]),
        axis=1,
    )
    mask = dists <= radius_miles
    result = permits_df.loc[mask].copy()
    result["distance_mi"] = dists[mask].round(2)
    return result.sort_values("distance_mi")


def operator_activity_summary(permits_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate permit activity by operator."""
    summary = (
        permits_df.groupby("operator")
        .agg(
            total_permits=("permit_id", "count"),
            counties=("county", "nunique"),
            formations=("formation", "nunique"),
            avg_lateral_ft=("planned_lateral_ft", "mean"),
            latest_permit=("date_filed", "max"),
            new_drill_count=("permit_type", lambda x: (x == "New Drill").sum()),
        )
        .reset_index()
        .sort_values("total_permits", ascending=False)
    )
    summary["avg_lateral_ft"] = summary["avg_lateral_ft"].round(0).astype(int)
    return summary


def monthly_permit_trend(permits_df: pd.DataFrame) -> pd.DataFrame:
    """Monthly permit counts."""
    df = permits_df.copy()
    df["month"] = df["date_filed"].dt.to_period("M").dt.to_timestamp()
    return df.groupby("month").agg(permits=("permit_id", "count")).reset_index()


def operator_monthly_trend(permits_df: pd.DataFrame, top_n: int = 8) -> pd.DataFrame:
    """Monthly permits for top N operators."""
    top_ops = permits_df["operator"].value_counts().head(top_n).index.tolist()
    df = permits_df[permits_df["operator"].isin(top_ops)].copy()
    df["month"] = df["date_filed"].dt.to_period("M").dt.to_timestamp()
    return (
        df.groupby(["month", "operator"])
        .agg(permits=("permit_id", "count"))
        .reset_index()
    )


def completion_design_stats(wells_df: pd.DataFrame) -> pd.DataFrame:
    """Completion design statistics by formation."""
    return (
        wells_df.groupby("formation")
        .agg(
            well_count=("well_id", "count"),
            avg_lateral_ft=("lateral_length_ft", "mean"),
            avg_stages=("stage_count", "mean"),
            avg_proppant_lbs=("proppant_lbs", "mean"),
            avg_fluid_bbl=("fluid_bbl", "mean"),
            avg_proppant_per_ft=("proppant_lbs", lambda x: (x / wells_df.loc[x.index, "lateral_length_ft"]).mean()),
            avg_ip30_oil=("ip30_oil_bpd", "mean"),
        )
        .reset_index()
        .sort_values("well_count", ascending=False)
    )


def production_benchmarks(wells_df: pd.DataFrame) -> pd.DataFrame:
    """Production benchmarks by operator."""
    return (
        wells_df.groupby("operator")
        .agg(
            well_count=("well_id", "count"),
            avg_ip30_oil=("ip30_oil_bpd", "mean"),
            avg_ip30_gas=("ip30_gas_mcfd", "mean"),
            avg_cum_180=("cum_oil_180d_bbl", "mean"),
            avg_lateral_ft=("lateral_length_ft", "mean"),
            avg_cost_mm=("well_cost_mm", "mean"),
        )
        .reset_index()
        .sort_values("avg_ip30_oil", ascending=False)
    )


def spacing_density(
    wells_df: pd.DataFrame,
    permits_df: pd.DataFrame,
    grid_size: float = 0.05,
) -> pd.DataFrame:
    """Compute drilling density on a lat/lon grid."""
    all_lats = pd.concat([wells_df["latitude"], permits_df["latitude"]])
    all_lons = pd.concat([wells_df["longitude"], permits_df["longitude"]])

    lat_bins = np.arange(all_lats.min() - 0.1, all_lats.max() + 0.1, grid_size)
    lon_bins = np.arange(all_lons.min() - 0.1, all_lons.max() + 0.1, grid_size)

    combined = pd.DataFrame({
        "latitude": pd.concat([wells_df["latitude"], permits_df["latitude"]]),
        "longitude": pd.concat([wells_df["longitude"], permits_df["longitude"]]),
    })

    combined["lat_bin"] = pd.cut(combined["latitude"], bins=lat_bins, labels=lat_bins[:-1])
    combined["lon_bin"] = pd.cut(combined["longitude"], bins=lon_bins, labels=lon_bins[:-1])

    density = (
        combined.groupby(["lat_bin", "lon_bin"])
        .size()
        .reset_index(name="count")
    )
    density["lat_bin"] = density["lat_bin"].astype(float)
    density["lon_bin"] = density["lon_bin"].astype(float)
    return density[density["count"] > 0]


def compute_threat_score(
    asset: pd.Series,
    offset_permits: pd.DataFrame,
    offset_wells: pd.DataFrame,
) -> dict:
    """
    Compute a competitive threat score for an MC asset.
    Returns dict with score components and total (0-100).
    """
    scores = {}

    # Nearby permit density (0-30)
    n_permits = len(offset_permits)
    scores["permit_density"] = min(30, n_permits * 2)

    # Recent activity (permits in last 90 days) (0-25)
    if len(offset_permits) > 0:
        recent = offset_permits[
            offset_permits["date_filed"] >= (pd.Timestamp.now() - pd.Timedelta(days=90))
        ]
        scores["recent_activity"] = min(25, len(recent) * 5)
    else:
        scores["recent_activity"] = 0

    # Number of competing operators (0-20)
    competing_ops = set()
    if len(offset_permits) > 0:
        competing_ops.update(offset_permits["operator"].unique())
    if len(offset_wells) > 0:
        competing_ops.update(offset_wells["operator"].unique())
    competing_ops.discard("MC Energy Partners")
    scores["operator_count"] = min(20, len(competing_ops) * 4)

    # Close proximity wells (<0.5 mi) (0-25)
    if len(offset_wells) > 0:
        close_wells = offset_wells[offset_wells["distance_mi"] < 0.5]
        scores["proximity_pressure"] = min(25, len(close_wells) * 5)
    else:
        scores["proximity_pressure"] = 0

    scores["total"] = sum(scores.values())
    return scores


def identify_drainage_risk(
    mc_assets: pd.DataFrame,
    wells_df: pd.DataFrame,
    permits_df: pd.DataFrame,
    radius: float = 1.0,
) -> pd.DataFrame:
    """Identify MC assets at risk from offset drainage."""
    rows = []
    for _, asset in mc_assets.iterrows():
        offset_w = find_offset_wells(asset["latitude"], asset["longitude"], wells_df, radius)
        offset_w = offset_w[offset_w["operator"] != "MC Energy Partners"]
        offset_p = find_offset_permits(asset["latitude"], asset["longitude"], permits_df, radius)
        offset_p = offset_p[offset_p["operator"] != "MC Energy Partners"]

        threat = compute_threat_score(asset, offset_p, offset_w)
        rows.append({
            "asset_name": asset["asset_name"],
            "county": asset["county"],
            "net_acres": asset["net_acres"],
            "formation": asset["formation"],
            "offset_wells": len(offset_w),
            "offset_permits": len(offset_p),
            "competing_operators": len(
                set(offset_w["operator"].unique()) | set(offset_p["operator"].unique())
            ),
            "threat_score": threat["total"],
            "risk_level": (
                "Critical" if threat["total"] >= 60
                else "High" if threat["total"] >= 40
                else "Moderate" if threat["total"] >= 20
                else "Low"
            ),
        })
    return pd.DataFrame(rows).sort_values("threat_score", ascending=False)


def detect_stressed_operators(
    wells_df: pd.DataFrame,
    permits_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Detect operators showing signs of development stress.
    Useful for M&A target identification.
    """
    bench = production_benchmarks(wells_df)
    activity = operator_activity_summary(permits_df)

    merged = bench.merge(activity[["operator", "total_permits", "latest_permit"]], on="operator", how="left")
    merged["total_permits"] = merged["total_permits"].fillna(0)

    # Stress signals: high cost, low production, slowing permits
    median_ip = merged["avg_ip30_oil"].median()
    median_cost = merged["avg_cost_mm"].median()

    merged["below_avg_production"] = merged["avg_ip30_oil"] < median_ip * 0.85
    merged["above_avg_cost"] = merged["avg_cost_mm"] > median_cost * 1.15
    merged["low_permit_activity"] = merged["total_permits"] < merged["total_permits"].median() * 0.5

    merged["stress_signals"] = (
        merged["below_avg_production"].astype(int)
        + merged["above_avg_cost"].astype(int)
        + merged["low_permit_activity"].astype(int)
    )
    merged["stress_level"] = merged["stress_signals"].map(
        {0: "Healthy", 1: "Watch", 2: "Stressed", 3: "Critical"}
    )
    return merged.sort_values("stress_signals", ascending=False)
