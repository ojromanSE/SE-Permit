"""
Synthetic data generator for the Strategic Market Intelligence System.
Generates realistic Permian Basin / Eagle Ford permit and well data.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import hashlib


OPERATORS = [
    "MC Energy Partners", "Pioneer Natural Resources", "Diamondback Energy",
    "ConocoPhillips", "EOG Resources", "Devon Energy", "Occidental Petroleum",
    "Apache Corporation", "Callon Petroleum", "Centennial Resource Development",
    "Laredo Petroleum", "Ovintiv", "Permian Resources", "Vital Energy",
    "Mewbourne Oil", "Fasken Oil & Ranch", "Henry Resources", "Surge Energy",
    "Ring Energy", "Highpeak Energy",
]

COUNTIES = [
    "Midland", "Martin", "Howard", "Glasscock", "Reagan", "Upton",
    "Ector", "Crane", "Ward", "Loving", "Reeves", "Pecos",
    "Lea", "Eddy",  # NM
]

FORMATIONS = [
    "Wolfcamp A", "Wolfcamp B", "Wolfcamp C", "Wolfcamp D",
    "Spraberry", "Lower Spraberry", "Upper Spraberry",
    "Bone Spring", "1st Bone Spring", "2nd Bone Spring", "3rd Bone Spring",
    "Dean", "Cline",
]

PERMIT_TYPES = ["New Drill", "Re-Entry", "Deepening", "Sidetrack", "Workover"]

# County centroid approximations (lat, lon)
COUNTY_COORDS = {
    "Midland": (31.97, -102.08), "Martin": (32.31, -101.95),
    "Howard": (32.31, -101.45), "Glasscock": (31.87, -101.52),
    "Reagan": (31.37, -101.52), "Upton": (31.37, -102.02),
    "Ector": (31.87, -102.55), "Crane": (31.42, -102.52),
    "Ward": (31.52, -103.10), "Loving": (31.85, -103.97),
    "Reeves": (31.32, -103.70), "Pecos": (30.82, -103.20),
    "Lea": (32.60, -103.40), "Eddy": (32.40, -104.20),
}


def _seed_from_string(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


def generate_permits(n: int = 800, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic permit records."""
    rng = np.random.default_rng(seed)
    end_date = datetime(2026, 2, 1)
    start_date = end_date - timedelta(days=365)

    records = []
    for i in range(n):
        operator = rng.choice(OPERATORS, p=_operator_weights(rng))
        county = rng.choice(COUNTIES, p=_county_weights(rng))
        formation = rng.choice(FORMATIONS)
        permit_type = rng.choice(PERMIT_TYPES, p=[0.70, 0.08, 0.07, 0.10, 0.05])
        date = start_date + timedelta(days=int(rng.integers(0, 365)))

        clat, clon = COUNTY_COORDS[county]
        lat = clat + rng.normal(0, 0.12)
        lon = clon + rng.normal(0, 0.12)

        lateral_length = int(rng.normal(9800, 1500))
        lateral_length = max(5000, min(15000, lateral_length))

        records.append({
            "permit_id": f"RRC-{date.year}-{100000 + i}",
            "date_filed": date.strftime("%Y-%m-%d"),
            "operator": operator,
            "county": county,
            "formation": formation,
            "permit_type": permit_type,
            "api_number": f"42-{rng.integers(100,500):03d}-{rng.integers(10000,99999):05d}",
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "planned_lateral_ft": lateral_length,
            "planned_depth_ft": int(rng.normal(10500, 1500)),
            "status": rng.choice(["Approved", "Pending", "Active"], p=[0.55, 0.25, 0.20]),
        })

    df = pd.DataFrame(records)
    df["date_filed"] = pd.to_datetime(df["date_filed"])
    return df.sort_values("date_filed").reset_index(drop=True)


def generate_wells(n: int = 600, seed: int = 99) -> pd.DataFrame:
    """Generate synthetic completed well records with production data."""
    rng = np.random.default_rng(seed)
    end_date = datetime(2026, 1, 1)
    start_date = end_date - timedelta(days=730)

    records = []
    for i in range(n):
        operator = rng.choice(OPERATORS, p=_operator_weights(rng))
        county = rng.choice(COUNTIES, p=_county_weights(rng))
        formation = rng.choice(FORMATIONS)
        spud_date = start_date + timedelta(days=int(rng.integers(0, 700)))
        comp_date = spud_date + timedelta(days=int(rng.integers(30, 120)))

        clat, clon = COUNTY_COORDS[county]
        lat = clat + rng.normal(0, 0.12)
        lon = clon + rng.normal(0, 0.12)

        lateral_length = int(rng.normal(9800, 1500))
        lateral_length = max(5000, min(15000, lateral_length))
        stage_count = max(15, int(lateral_length / rng.normal(220, 30)))
        proppant_per_ft = rng.normal(2200, 400)
        total_proppant = int(proppant_per_ft * lateral_length)
        fluid_per_ft = rng.normal(55, 12)
        total_fluid = int(fluid_per_ft * lateral_length)

        # IP30 oil bbl/d  -- varies by formation & county
        base_ip = _formation_ip(formation, rng)
        ip30_oil = max(100, int(base_ip * rng.normal(1.0, 0.25)))
        ip30_gas = int(ip30_oil * rng.normal(3.5, 1.2))  # mcf/d
        cum_oil_180 = int(ip30_oil * 180 * rng.normal(0.45, 0.08))

        records.append({
            "well_id": f"W-{200000 + i}",
            "api_number": f"42-{rng.integers(100,500):03d}-{rng.integers(10000,99999):05d}",
            "operator": operator,
            "county": county,
            "formation": formation,
            "spud_date": spud_date.strftime("%Y-%m-%d"),
            "completion_date": comp_date.strftime("%Y-%m-%d"),
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "lateral_length_ft": lateral_length,
            "true_vertical_depth_ft": int(rng.normal(10500, 1500)),
            "stage_count": stage_count,
            "proppant_lbs": total_proppant,
            "fluid_bbl": total_fluid,
            "ip30_oil_bpd": ip30_oil,
            "ip30_gas_mcfd": max(50, ip30_gas),
            "cum_oil_180d_bbl": cum_oil_180,
            "well_cost_mm": round(rng.normal(9.5, 1.8), 2),
        })

    df = pd.DataFrame(records)
    df["spud_date"] = pd.to_datetime(df["spud_date"])
    df["completion_date"] = pd.to_datetime(df["completion_date"])
    return df.sort_values("completion_date").reset_index(drop=True)


def generate_mc_assets(seed: int = 7) -> pd.DataFrame:
    """Generate MC Energy Partners asset positions."""
    rng = np.random.default_rng(seed)
    assets = [
        {"asset_name": "MC-Midland Unit A", "county": "Midland", "net_acres": 4200,
         "formation": "Wolfcamp A", "latitude": 31.98, "longitude": -102.10},
        {"asset_name": "MC-Midland Unit B", "county": "Midland", "net_acres": 3100,
         "formation": "Spraberry", "latitude": 31.94, "longitude": -102.05},
        {"asset_name": "MC-Martin Block", "county": "Martin", "net_acres": 5600,
         "formation": "Wolfcamp B", "latitude": 32.30, "longitude": -101.92},
        {"asset_name": "MC-Howard Lease", "county": "Howard", "net_acres": 2800,
         "formation": "Wolfcamp A", "latitude": 32.28, "longitude": -101.48},
        {"asset_name": "MC-Reagan South", "county": "Reagan", "net_acres": 6100,
         "formation": "Wolfcamp C", "latitude": 31.35, "longitude": -101.55},
        {"asset_name": "MC-Upton West", "county": "Upton", "net_acres": 3400,
         "formation": "Spraberry", "latitude": 31.40, "longitude": -102.00},
        {"asset_name": "MC-Ector Position", "county": "Ector", "net_acres": 1900,
         "formation": "Wolfcamp A", "latitude": 31.85, "longitude": -102.50},
        {"asset_name": "MC-Reeves Deep", "county": "Reeves", "net_acres": 7200,
         "formation": "Bone Spring", "latitude": 31.30, "longitude": -103.65},
    ]
    return pd.DataFrame(assets)


def _operator_weights(rng) -> np.ndarray:
    """Non-uniform operator distribution -- MC gets ~8%."""
    w = np.ones(len(OPERATORS))
    w[0] = 4.0  # MC Energy Partners
    w[1] = 3.0  # Pioneer
    w[2] = 2.5
    w[3] = 2.5
    w[4] = 2.0
    return w / w.sum()


def _county_weights(rng) -> np.ndarray:
    w = np.array([3.0, 2.5, 2.0, 1.5, 1.5, 1.5, 2.0, 1.0, 1.2, 0.8, 2.5, 1.0, 2.0, 1.5])
    return w / w.sum()


def _formation_ip(formation: str, rng) -> float:
    """Base IP30 by formation (bbl/d)."""
    base = {
        "Wolfcamp A": 850, "Wolfcamp B": 700, "Wolfcamp C": 550, "Wolfcamp D": 450,
        "Spraberry": 600, "Lower Spraberry": 650, "Upper Spraberry": 550,
        "Bone Spring": 750, "1st Bone Spring": 780, "2nd Bone Spring": 720,
        "3rd Bone Spring": 680, "Dean": 500, "Cline": 480,
    }
    return base.get(formation, 600)
