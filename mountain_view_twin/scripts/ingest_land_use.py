"""
Ingest Mountain View General Plan land use designations from ArcGIS Hub.

Usage:
    python ingest_land_use.py
"""

import argparse
import logging
import sys

import geopandas as gpd

from config import ARCGIS_LAND_USE_URL, SRID
from arcgis_client import fetch_all_features
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_land_use() -> gpd.GeoDataFrame:
    """Fetch General Plan land use designations from ArcGIS Hub."""
    gdf = fetch_all_features(ARCGIS_LAND_USE_URL)

    if gdf.empty:
        return gdf

    logger.info(f"Raw columns: {list(gdf.columns)}")

    # Field names from MV MapServer endpoint
    col_map = {
        "LANDUSECODE": "lu_code",
        "LANDUSEDESC": "lu_designation",
        "NOTES": "description",
    }

    rename = {k: v for k, v in col_map.items() if k in gdf.columns}
    gdf = gdf.rename(columns=rename)

    keep = ["lu_code", "lu_designation", "description", "geometry"]
    gdf = gdf[[c for c in keep if c in gdf.columns]]
    gdf = gdf[gdf.geometry.notnull()]
    gdf = gdf.set_crs(f"EPSG:{SRID}", allow_override=True)

    logger.info(f"GeoDataFrame ready: {len(gdf)} land use zones")
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Ingest MV land use into PostGIS")
    parser.add_argument("--append", action="store_true")
    args = parser.parse_args()

    gdf = fetch_land_use()
    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "land_use", if_exists=mode)
    logger.info(f"Loaded {count} land use zones into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
