"""
Ingest SFMTA transit stops from DataSF into PostGIS.

Fetches from dataset i28k-bkz6. Small dataset (~3,500 rows).
Creates Point geometry from latitude/longitude.

Usage:
    python ingest_transit_stops.py
    python ingest_transit_stops.py --limit 1000
"""

import argparse
import logging
import sys

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from sodapy import Socrata

from config import (
    SOCRATA_DOMAIN, SOCRATA_APP_TOKEN, DATASET_TRANSIT_STOPS, SRID
)
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_transit_stops(limit: int = 10000) -> gpd.GeoDataFrame:
    """
    Fetch SFMTA transit stop locations from Socrata API.

    Small dataset — single fetch is sufficient.

    Args:
        limit: Max records to fetch.

    Returns:
        GeoDataFrame with transit stop Point geometries.
    """
    client = Socrata(SOCRATA_DOMAIN, SOCRATA_APP_TOKEN)

    logger.info(f"Fetching transit stops (limit={limit})")
    records = client.get(DATASET_TRANSIT_STOPS, limit=limit)
    client.close()

    if not records:
        logger.warning("No transit stop records returned")
        return gpd.GeoDataFrame()

    df = pd.DataFrame.from_records(records)
    logger.info(f"Fetched {len(df)} transit stop records")

    # Normalize column names
    col_map = {
        "stopid": "stop_id",
        "stop_id": "stop_id",
        "stopname": "stop_name",
        "stop_name": "stop_name",
        "shelter": "shelter",
        "supervisor_district": "supervisor_district",
        "supdist": "supervisor_district",
    }
    rename = {k: v for k, v in col_map.items() if k in df.columns}
    df = df.rename(columns=rename)

    # Parse coordinates
    for col in ["latitude", "longitude"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    has_coords = df["latitude"].notnull() & df["longitude"].notnull()
    logger.info(f"  {has_coords.sum()} stops with valid coordinates")

    geometries = [
        Point(row["longitude"], row["latitude"]) if has_coords.iloc[i] else None
        for i, (_, row) in enumerate(df.iterrows())
    ]

    keep = ["stop_id", "stop_name", "shelter", "supervisor_district",
            "latitude", "longitude"]
    df = df[[c for c in keep if c in df.columns]]

    gdf = gpd.GeoDataFrame(df, geometry=geometries, crs=f"EPSG:{SRID}")
    gdf = gdf[gdf.geometry.notnull()]

    logger.info(f"GeoDataFrame ready: {len(gdf)} transit stops")
    return gdf


def main():
    parser = argparse.ArgumentParser(
        description="Ingest SFMTA transit stops into PostGIS"
    )
    parser.add_argument("--limit", type=int, default=10000,
                        help="Max records to fetch")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_transit_stops(limit=args.limit)

    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "transit_stops", if_exists=mode)
    logger.info(f"Loaded {count} transit stops into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
