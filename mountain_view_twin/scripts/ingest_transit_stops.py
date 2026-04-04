"""
Ingest VTA transit stops from GTFS feed into PostGIS.

Downloads the VTA GTFS zip, extracts stops.txt, and filters to
stops within the Mountain View bounding box.

Usage:
    python ingest_transit_stops.py
"""

import argparse
import io
import logging
import sys
import zipfile

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point

from config import VTA_GTFS_URL, MV_BBOX, SRID
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_transit_stops() -> gpd.GeoDataFrame:
    """
    Download VTA GTFS feed and extract stops within Mountain View.

    Returns:
        GeoDataFrame with transit stop Point geometries.
    """
    logger.info(f"Downloading VTA GTFS from {VTA_GTFS_URL}")
    resp = requests.get(VTA_GTFS_URL, timeout=60)
    resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        with zf.open("stops.txt") as f:
            df = pd.read_csv(f)

    logger.info(f"GTFS stops.txt: {len(df)} total stops")

    # Filter to Mountain View bounding box
    south, west, north, east = MV_BBOX
    mask = (
        (df["stop_lat"] >= south) & (df["stop_lat"] <= north) &
        (df["stop_lon"] >= west) & (df["stop_lon"] <= east)
    )
    df = df[mask].copy()
    logger.info(f"  {len(df)} stops within Mountain View bbox")

    if df.empty:
        return gpd.GeoDataFrame()

    geometries = [
        Point(row["stop_lon"], row["stop_lat"])
        for _, row in df.iterrows()
    ]

    col_map = {
        "stop_id": "stop_id",
        "stop_name": "stop_name",
        "stop_code": "stop_code",
        "stop_lat": "latitude",
        "stop_lon": "longitude",
        "location_type": "location_type",
    }
    rename = {k: v for k, v in col_map.items() if k in df.columns}
    df = df.rename(columns=rename)

    keep = ["stop_id", "stop_name", "stop_code", "latitude", "longitude",
            "location_type"]
    df = df[[c for c in keep if c in df.columns]]

    # Ensure stop_id is string for consistency
    df["stop_id"] = df["stop_id"].astype(str)

    gdf = gpd.GeoDataFrame(df, geometry=geometries, crs=f"EPSG:{SRID}")
    logger.info(f"GeoDataFrame ready: {len(gdf)} transit stops")
    return gdf


def main():
    parser = argparse.ArgumentParser(
        description="Ingest VTA transit stops into PostGIS"
    )
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_transit_stops()

    if gdf.empty:
        logger.error("No transit stops found within Mountain View")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "transit_stops", if_exists=mode)
    logger.info(f"Loaded {count} transit stops into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
