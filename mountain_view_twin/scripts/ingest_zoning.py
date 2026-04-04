"""
Ingest Mountain View zoning districts from ArcGIS Hub into PostGIS.

Small dataset — zoning boundaries for the City of Mountain View.

Usage:
    python ingest_zoning.py
"""

import argparse
import logging
import sys

import geopandas as gpd

from config import ARCGIS_ZONING_URL, SRID
from arcgis_client import fetch_all_features
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_zoning() -> gpd.GeoDataFrame:
    """Fetch zoning district boundaries from ArcGIS Hub."""
    gdf = fetch_all_features(ARCGIS_ZONING_URL)

    if gdf.empty:
        return gdf

    logger.info(f"Raw columns: {list(gdf.columns)}")

    # Field names from MV MapServer endpoint
    col_map = {
        "ZONECLASS": "zone_code",
        "ZONEDESC": "zone_name",
        "ZONELABEL": "description",
        "PRECPLAN": "precise_plan",
    }

    rename = {k: v for k, v in col_map.items() if k in gdf.columns}
    gdf = gdf.rename(columns=rename)

    keep = ["zone_code", "zone_name", "description", "precise_plan", "geometry"]
    gdf = gdf[[c for c in keep if c in gdf.columns]]
    gdf = gdf[gdf.geometry.notnull()]
    gdf = gdf.set_crs(f"EPSG:{SRID}", allow_override=True)

    logger.info(f"GeoDataFrame ready: {len(gdf)} zoning districts")
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Ingest MV zoning districts into PostGIS")
    parser.add_argument("--append", action="store_true")
    args = parser.parse_args()

    gdf = fetch_zoning()
    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "zoning_districts", if_exists=mode)
    logger.info(f"Loaded {count} zoning districts into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
