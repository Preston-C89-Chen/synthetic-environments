"""
Ingest Commercial Vacancy Tax records from DataSF into PostGIS.

Fetches from dataset rzkk-54yv. Creates Point geometry from lat/lon.
The parcelnumber field joins to parcels.blklot.

Usage:
    python ingest_vacancies.py
    python ingest_vacancies.py --tax-year 2024
    python ingest_vacancies.py --limit 5000
"""

import argparse
import logging
import sys

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from sodapy import Socrata

from config import (
    SOCRATA_DOMAIN, SOCRATA_APP_TOKEN, DATASET_VACANCIES, SRID
)
from db import gdf_to_postgis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def fetch_vacancies(limit: int = 50000, tax_year: str = None) -> gpd.GeoDataFrame:
    """
    Fetch vacancy records from Socrata API.

    Creates Point geometry from latitude/longitude columns.
    Optionally filters by tax_year.

    Args:
        limit: Max records to fetch.
        tax_year: Filter to specific tax year (e.g., '2024').

    Returns:
        GeoDataFrame with vacancy Point geometries.
    """
    client = Socrata(SOCRATA_DOMAIN, SOCRATA_APP_TOKEN)

    where_clause = f"tax_year='{tax_year}'" if tax_year else None

    logger.info(f"Fetching vacancies (limit={limit}, tax_year={tax_year})")
    records = client.get(DATASET_VACANCIES, limit=limit, where=where_clause)
    client.close()

    if not records:
        logger.warning("No vacancy records returned")
        return gpd.GeoDataFrame()

    df = pd.DataFrame.from_records(records)
    logger.info(f"Fetched {len(df)} vacancy records")

    # Build geometry from lat/lon
    df["latitude"] = pd.to_numeric(df.get("latitude"), errors="coerce")
    df["longitude"] = pd.to_numeric(df.get("longitude"), errors="coerce")

    has_coords = df["latitude"].notnull() & df["longitude"].notnull()
    logger.info(f"  {has_coords.sum()} records with valid coordinates")

    geometries = [
        Point(row["longitude"], row["latitude"]) if has_coords.iloc[i] else None
        for i, (_, row) in enumerate(df.iterrows())
    ]

    # Normalize columns
    col_map = {
        "parcel_number": "parcelnumber",
        "parcelnumber": "parcelnumber",
        "block": "block",
        "lot": "lot",
        "location_address": "address",
        "address": "address",
        "tax_year": "tax_year",
        "filed": "filed",
        "vacant": "vacant",
        "rate": "rate",
        "filer_type": "filer_type",
        "entity": "entity",
        "analysis_neighborhood": "analysis_neighborhood",
        "supervisor_district": "supervisor_district",
    }
    rename = {k: v for k, v in col_map.items() if k in df.columns}
    df = df.rename(columns=rename)

    keep = ["parcelnumber", "block", "lot", "address", "tax_year", "filed",
            "vacant", "rate", "filer_type", "entity",
            "analysis_neighborhood", "supervisor_district",
            "latitude", "longitude"]
    df = df[[c for c in keep if c in df.columns]]

    if "rate" in df.columns:
        df["rate"] = pd.to_numeric(df["rate"], errors="coerce")

    # Strip hyphens from parcelnumber to match parcels.blklot format
    # e.g. "6472-021A" → "6472021A"
    if "parcelnumber" in df.columns:
        df["parcelnumber"] = df["parcelnumber"].str.replace("-", "", regex=False)

    gdf = gpd.GeoDataFrame(df, geometry=geometries, crs=f"EPSG:{SRID}")
    return gdf


def main():
    parser = argparse.ArgumentParser(
        description="Ingest commercial vacancies into PostGIS"
    )
    parser.add_argument("--limit", type=int, default=50000,
                        help="Max records to fetch")
    parser.add_argument("--tax-year", type=str, default=None,
                        help="Filter to specific tax year (e.g., '2024')")
    parser.add_argument("--append", action="store_true",
                        help="Append to existing table instead of replacing")
    args = parser.parse_args()

    gdf = fetch_vacancies(limit=args.limit, tax_year=args.tax_year)

    if gdf.empty:
        logger.error("No data to load")
        sys.exit(1)

    mode = "append" if args.append else "replace"
    count = gdf_to_postgis(gdf, "commercial_vacancies", if_exists=mode)
    logger.info(f"Loaded {count} vacancy records into PostGIS (mode={mode})")


if __name__ == "__main__":
    main()
