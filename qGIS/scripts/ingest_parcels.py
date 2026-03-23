"""
Ingest SF Assessor Parcel boundaries from DataSF into PostGIS.

Fetches active parcels with multipolygon geometry from the Socrata API
(dataset acdm-wktn, ~213k rows) and writes them to the 'parcels' table.
Parcels are the foundation layer — blklot is the universal join key.

Usage:
    python ingest_parcels.py
    python ingest_parcels.py --limit 5000
    python ingest_parcels.py --active-only
"""

import argparse
import logging
import sys

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape, MultiPolygon
from sodapy import Socrata

from config import (
    SOCRATA_DOMAIN, SOCRATA_APP_TOKEN, DATASET_PARCELS, SRID
)
from db import get_engine, gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

PAGE_SIZE = 50000


def fetch_parcels(limit: int = 0, active_only: bool = True) -> gpd.GeoDataFrame:
    """
    Pull parcel records from Socrata API and return as GeoDataFrame.

    Paginates in batches of PAGE_SIZE. Converts the 'the_geom' / 'shape'
    column into Shapely MultiPolygon geometries. Sets CRS to EPSG:4326.

    Args:
        limit: Max total records (0 = all).
        active_only: Only fetch active parcels.

    Returns:
        GeoDataFrame with parcel geometries.
    """
    client = Socrata(SOCRATA_DOMAIN, SOCRATA_APP_TOKEN)
    all_records = []
    offset = 0

    where_clause = "active='true'" if active_only else None

    while True:
        batch_limit = PAGE_SIZE
        if limit > 0:
            batch_limit = min(PAGE_SIZE, limit - len(all_records))
            if batch_limit <= 0:
                break

        logger.info(f"Fetching parcels offset={offset} limit={batch_limit}")
        records = client.get(
            DATASET_PARCELS,
            limit=batch_limit,
            offset=offset,
            where=where_clause,
        )

        if not records:
            break

        all_records.extend(records)
        offset += len(records)
        logger.info(f"  Fetched {len(records)} rows (total: {len(all_records)})")

        if len(records) < batch_limit:
            break

    client.close()

    if not all_records:
        logger.warning("No parcel records returned from API")
        return gpd.GeoDataFrame()

    df = pd.DataFrame.from_records(all_records)
    logger.info(f"Total records fetched: {len(df)}")

    # Convert geometry — Socrata returns GeoJSON in 'the_geom' or 'shape'
    geom_col = None
    for col in ["the_geom", "shape", "multipolygon"]:
        if col in df.columns:
            geom_col = col
            break

    if geom_col is None:
        logger.error(f"No geometry column found. Columns: {list(df.columns)}")
        sys.exit(1)

    geometries = []
    for _, row in df.iterrows():
        geom_data = row[geom_col]
        if geom_data and isinstance(geom_data, dict):
            geom = shape(geom_data)
            if geom.geom_type == "Polygon":
                geom = MultiPolygon([geom])
            geometries.append(geom)
        else:
            geometries.append(None)

    df = df.drop(columns=[geom_col])

    # Drop duplicate source columns before renaming (API may return both
    # 'supdist' and 'supervisor_district', 'nhood' and 'analysis_neighborhood', etc.)
    if "supdist" in df.columns and "supervisor_district" in df.columns:
        df = df.drop(columns=["supdist"])
    if "nhood" in df.columns and "analysis_neighborhood" in df.columns:
        df = df.drop(columns=["nhood"])

    # Normalize column names
    col_map = {
        "mapblklot": "mapblklot",
        "blklot": "blklot",
        "block_num": "block_num",
        "lot_num": "lot_num",
        "from_st": "from_address",
        "to_st": "to_address",
        "street": "street_name",
        "st_type": "street_type",
        "zoning_code": "zoning_code",
        "zoning_sim": "zoning_district",
        "active": "active",
        "supdist": "supervisor_district",
        "supervisor_district": "supervisor_district",
        "nhood": "analysis_neighborhood",
        "analysis_neighborhood": "analysis_neighborhood",
    }
    rename = {k: v for k, v in col_map.items() if k in df.columns and k != v}
    df = df.rename(columns=rename)

    # Keep only columns that match our schema — deduplicate the target names
    keep_cols = list(dict.fromkeys(col_map.values()))
    df = df[[c for c in keep_cols if c in df.columns]]

    # Drop any remaining duplicate columns
    df = df.loc[:, ~df.columns.duplicated()]

    gdf = gpd.GeoDataFrame(df, geometry=geometries, crs=f"EPSG:{SRID}")
    gdf = gdf[gdf.geometry.notnull()]

    logger.info(f"GeoDataFrame ready: {len(gdf)} parcels with valid geometry")
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Ingest SF parcels into PostGIS")
    parser.add_argument("--limit", type=int, default=0,
                        help="Max records to fetch (0 = all)")
    parser.add_argument("--active-only", action="store_true", default=True,
                        help="Only ingest active parcels")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_parcels(limit=args.limit, active_only=args.active_only)

    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "parcels", if_exists=mode)
    logger.info(f"Loaded {count} parcels into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
