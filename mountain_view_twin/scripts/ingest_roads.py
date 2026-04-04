"""
Ingest road network from OpenStreetMap via Overpass API.

Queries OSM for all roads within the Mountain View bounding box.

Usage:
    python ingest_roads.py
"""

import argparse
import logging
import sys

from config import MV_BBOX
from arcgis_client import fetch_osm_roads
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(
        description="Ingest OSM road network into PostGIS"
    )
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_osm_roads(MV_BBOX)

    if gdf.empty:
        logger.error("No roads returned from Overpass API")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "roads", if_exists=mode)
    logger.info(f"Loaded {count} roads into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
