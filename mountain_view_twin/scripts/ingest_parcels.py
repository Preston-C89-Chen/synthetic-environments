"""
Ingest Mountain View parcel boundaries from ArcGIS Hub into PostGIS.

Fetches parcel polygons from the City of Mountain View FeatureServer
and writes them to the 'parcels' table. APN is the universal join key.

Usage:
    python ingest_parcels.py
    python ingest_parcels.py --limit 5000
"""

import argparse
import logging
import sys

import geopandas as gpd

from config import ARCGIS_PARCELS_URL, SRID
from arcgis_client import fetch_all_features
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_parcels(limit: int = 0) -> gpd.GeoDataFrame:
    """
    Pull parcel records from ArcGIS Hub and return as GeoDataFrame.

    Args:
        limit: Max total records (0 = all).

    Returns:
        GeoDataFrame with parcel geometries.
    """
    page_size = 2000 if limit == 0 else min(2000, limit)
    gdf = fetch_all_features(ARCGIS_PARCELS_URL, page_size=page_size)

    if gdf.empty:
        return gdf

    if limit > 0:
        gdf = gdf.head(limit)

    logger.info(f"Raw columns: {list(gdf.columns)}")

    # Field names from MV MapServer endpoint
    col_map = {
        "APN": "apn",
        "SITUS_HOUSE_NUMBER": "situs_house_number",
        "SITUS_STREET_NAME": "situs_street_name",
        "SITUS_STREET_TYPE": "situs_street_type",
        "SITUS_CITY_NAME": "situs_city",
        "SITUS_ZIP_CODE": "situs_zip",
        "TAX_RATE_AREA": "tax_rate_area",
    }

    rename = {k: v for k, v in col_map.items() if k in gdf.columns}
    gdf = gdf.rename(columns=rename)

    if "apn" not in gdf.columns:
        logger.error(f"No APN column found. Available: {list(gdf.columns)}")
        sys.exit(1)

    # Build site_address from component fields
    addr_parts = []
    for _, row in gdf.iterrows():
        parts = []
        for col in ["situs_house_number", "situs_street_name", "situs_street_type"]:
            if col in gdf.columns and row.get(col):
                parts.append(str(row[col]).strip())
        addr_parts.append(" ".join(parts) if parts else None)
    gdf["site_address"] = addr_parts

    keep = ["apn", "site_address", "situs_city", "situs_zip",
            "tax_rate_area", "geometry"]
    gdf = gdf[[c for c in keep if c in gdf.columns]]

    gdf = gdf[gdf.geometry.notnull()]
    gdf = gdf.set_crs(f"EPSG:{SRID}", allow_override=True)

    logger.info(f"GeoDataFrame ready: {len(gdf)} parcels with valid geometry")
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Ingest MV parcels into PostGIS")
    parser.add_argument("--limit", type=int, default=0,
                        help="Max records to fetch (0 = all)")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_parcels(limit=args.limit)

    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "parcels", if_exists=mode)
    logger.info(f"Loaded {count} parcels into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
