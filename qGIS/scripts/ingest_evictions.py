"""
Ingest Eviction Notices from DataSF into PostGIS.

Fetches from dataset 5cei-gny5. Converts checkbox cause columns
to boolean. Creates Point geometry from the 'shape' field.

Usage:
    python ingest_evictions.py
    python ingest_evictions.py --since 2020-01-01
    python ingest_evictions.py --limit 10000
"""

import argparse
import logging
import sys

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape, Point
from sodapy import Socrata

from config import (
    SOCRATA_DOMAIN, SOCRATA_APP_TOKEN, DATASET_EVICTIONS, SRID
)
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BOOL_COLUMNS = [
    "non_payment", "breach", "nuisance", "illegal_use",
    "owner_move_in", "demolition", "ellis_act_withdrawal",
    "capital_improvement", "development", "other_cause",
]


def fetch_evictions(limit: int = 50000, since_date: str = None) -> gpd.GeoDataFrame:
    """
    Fetch eviction notices from Socrata API.

    Converts Socrata 'true'/'false' strings to Python booleans for
    cause columns. Parses geometry from the 'shape' Point field.

    Args:
        limit: Max records to fetch.
        since_date: Only fetch evictions filed after this date (YYYY-MM-DD).

    Returns:
        GeoDataFrame with eviction Point geometries.
    """
    client = Socrata(SOCRATA_DOMAIN, SOCRATA_APP_TOKEN)

    where_clause = f"file_date > '{since_date}'" if since_date else None

    logger.info(f"Fetching evictions (limit={limit}, since={since_date})")
    records = client.get(DATASET_EVICTIONS, limit=limit, where=where_clause)
    client.close()

    if not records:
        logger.warning("No eviction records returned")
        return gpd.GeoDataFrame()

    df = pd.DataFrame.from_records(records)
    logger.info(f"Fetched {len(df)} eviction records")

    # Convert boolean columns
    for col in BOOL_COLUMNS:
        if col in df.columns:
            df[col] = df[col].map(
                {"true": True, "True": True, "false": False, "False": False}
            ).fillna(False)

    # Parse geometry
    geom_col = None
    for col in ["shape", "the_geom", "location"]:
        if col in df.columns:
            geom_col = col
            break

    geometries = []
    if geom_col:
        for _, row in df.iterrows():
            geom_data = row[geom_col]
            if geom_data and isinstance(geom_data, dict):
                try:
                    geometries.append(shape(geom_data))
                except Exception:
                    geometries.append(None)
            else:
                geometries.append(None)
        df = df.drop(columns=[geom_col])
    else:
        # Fallback: try latitude/longitude
        if "latitude" in df.columns and "longitude" in df.columns:
            df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
            df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
            geometries = [
                Point(row["longitude"], row["latitude"])
                if pd.notnull(row.get("latitude")) and pd.notnull(row.get("longitude"))
                else None
                for _, row in df.iterrows()
            ]
        else:
            logger.warning("No geometry or coordinate columns found")
            geometries = [None] * len(df)

    # Parse file_date
    if "file_date" in df.columns:
        df["file_date"] = pd.to_datetime(df["file_date"], errors="coerce").dt.date

    # Normalize columns
    rename = {
        "eviction_id": "eviction_id",
        "address": "address",
        "city": "city",
        "state": "state",
        "zip": "zip",
        "file_date": "file_date",
        "supervisor_district": "supervisor_district",
        "neighborhood": "neighborhood",
        "neighborhoods_analysis_boundaries": "neighborhood",
    }
    rename = {k: v for k, v in rename.items() if k in df.columns}
    df = df.rename(columns=rename)

    keep = ["eviction_id", "address", "city", "state", "zip", "file_date",
            "supervisor_district", "neighborhood"] + BOOL_COLUMNS
    df = df[[c for c in keep if c in df.columns]]

    if "supervisor_district" in df.columns:
        df["supervisor_district"] = (
            pd.to_numeric(df["supervisor_district"], errors="coerce")
            .astype("Int64")  # nullable integer — avoids float "1.0"
        )

    gdf = gpd.GeoDataFrame(df, geometry=geometries, crs=f"EPSG:{SRID}")
    return gdf


def main():
    parser = argparse.ArgumentParser(
        description="Ingest eviction notices into PostGIS"
    )
    parser.add_argument("--limit", type=int, default=50000,
                        help="Max records to fetch")
    parser.add_argument("--since", type=str, default=None,
                        help="Only fetch evictions filed after this date (YYYY-MM-DD)")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_evictions(limit=args.limit, since_date=args.since)

    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "eviction_notices", if_exists=mode)
    logger.info(f"Loaded {count} eviction records into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
