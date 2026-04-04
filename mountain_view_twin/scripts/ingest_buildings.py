"""
Ingest building footprints from City of Mountain View ArcGIS into PostGIS.

Uses the official BuildingFootprintMV FeatureServer. Falls back to
OpenStreetMap Overpass API if the ArcGIS endpoint is unavailable.

Usage:
    python ingest_buildings.py
    python ingest_buildings.py --source osm
"""

import argparse
import logging
import sys

from config import ARCGIS_BUILDINGS_URL, MV_BBOX, SRID
from arcgis_client import fetch_all_features, fetch_osm_buildings
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_buildings_arcgis():
    """Fetch building footprints from MV ArcGIS FeatureServer."""
    gdf = fetch_all_features(ARCGIS_BUILDINGS_URL)

    if gdf.empty:
        return gdf

    logger.info(f"Raw columns: {list(gdf.columns)}")

    # Field names from MV FeatureServer
    col_map = {
        "BUILDINGID": "osm_id",  # reuse schema column for building ID
        "TYPE": "building_type",
        "NAME": "name",
        "NUMSTORIES": "levels",
        "BLDGHEIGHT": "height",
    }

    rename = {k: v for k, v in col_map.items() if k in gdf.columns}
    gdf = gdf.rename(columns=rename)

    keep = ["osm_id", "building_type", "name", "levels", "height", "geometry"]
    gdf = gdf[[c for c in keep if c in gdf.columns]]
    gdf = gdf[gdf.geometry.notnull()]
    gdf = gdf.set_crs(f"EPSG:{SRID}", allow_override=True)

    if "levels" in gdf.columns:
        import pandas as pd
        gdf["levels"] = pd.to_numeric(gdf["levels"], errors="coerce").astype("Int64")
    if "height" in gdf.columns:
        import pandas as pd
        gdf["height"] = pd.to_numeric(gdf["height"], errors="coerce")

    logger.info(f"GeoDataFrame ready: {len(gdf)} buildings")
    return gdf


def main():
    parser = argparse.ArgumentParser(
        description="Ingest building footprints into PostGIS"
    )
    parser.add_argument("--source", choices=["arcgis", "osm"], default="arcgis",
                        help="Data source: arcgis (MV official) or osm (Overpass)")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    if args.source == "arcgis":
        gdf = fetch_buildings_arcgis()
        if gdf.empty:
            logger.warning("ArcGIS returned no data, falling back to OSM")
            gdf = fetch_osm_buildings(MV_BBOX)
    else:
        gdf = fetch_osm_buildings(MV_BBOX)

    if gdf.empty:
        logger.error("No buildings returned")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "buildings", if_exists=mode)
    logger.info(f"Loaded {count} buildings into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
