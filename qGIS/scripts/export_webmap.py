"""
Export PostGIS analysis results to static GeoJSON files and generate
a standalone Leaflet web map.

Exports layers:
    - parcels: simplified parcel boundaries
    - vacancies: vacancy points with status
    - morans_clusters: LISA cluster assignments (HH/HL/LH/LL)
    - risk_scores: GWR predicted P(vacancy)

Usage:
    python export_webmap.py
    python export_webmap.py --layers vacancies,morans_clusters
    python export_webmap.py --simplify 0.0001
"""

import argparse
import json
import logging
from pathlib import Path

import geopandas as gpd

from config import WEBMAP_DATA_DIR
from db import postgis_to_gdf

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

LAYER_QUERIES = {
    "parcels": """
        SELECT blklot, analysis_neighborhood, zoning_district,
               supervisor_district,
               ST_Simplify(geometry, 0.0001) AS geometry
        FROM parcels
        WHERE active = TRUE AND geometry IS NOT NULL
    """,
    "vacancies": """
        SELECT parcelnumber AS blklot, address, vacant, tax_year,
               rate, geometry
        FROM commercial_vacancies
        WHERE geometry IS NOT NULL
    """,
    "morans_clusters": """
        SELECT blklot, score AS lisa_score, cluster_label, p_value, geometry
        FROM mv_parcel_risk
        WHERE analysis_type = 'morans_i'
          AND geometry IS NOT NULL
    """,
    "risk_scores": """
        SELECT blklot, score AS risk_probability, cluster_label AS risk_level,
               geometry
        FROM mv_parcel_risk
        WHERE analysis_type = 'gwr'
          AND geometry IS NOT NULL
    """,
    "transit_stops": """
        SELECT stop_id, stop_name, geometry
        FROM transit_stops
        WHERE geometry IS NOT NULL
    """,
    "evictions": """
        SELECT eviction_id, address, file_date::text, neighborhood, geometry
        FROM eviction_notices
        WHERE geometry IS NOT NULL
    """,
}


def export_geojson(layer_name: str, query: str, output_dir: Path) -> Path:
    """
    Export a single PostGIS query to a GeoJSON file.

    Reprojects to EPSG:4326 if not already.

    Args:
        layer_name: Name for the output file.
        query: SQL query with geometry column.
        output_dir: Output directory path.

    Returns:
        Output file path.
    """
    logger.info(f"Exporting {layer_name}...")
    try:
        gdf = postgis_to_gdf(query)
    except Exception as e:
        logger.warning(f"  Skipping {layer_name}: {e}")
        return None

    if gdf.empty:
        logger.warning(f"  {layer_name}: no data returned")
        return None

    # Ensure WGS84
    if gdf.crs and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)

    output_path = output_dir / f"{layer_name}.geojson"
    gdf.to_file(output_path, driver="GeoJSON")
    size_mb = output_path.stat().st_size / (1024 * 1024)
    logger.info(f"  {layer_name}: {len(gdf)} features, {size_mb:.1f} MB")
    return output_path


def export_all(layers: list, output_dir: Path) -> list:
    """Export requested layers to GeoJSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    exported = []

    for name in layers:
        if name not in LAYER_QUERIES:
            logger.warning(f"Unknown layer: {name}")
            continue
        path = export_geojson(name, LAYER_QUERIES[name], output_dir)
        if path:
            exported.append(name)

    return exported


def main():
    parser = argparse.ArgumentParser(
        description="Export PostGIS data to GeoJSON for web map"
    )
    parser.add_argument("--layers", type=str, default="all",
                        help="Comma-separated layer names, or 'all'")
    parser.add_argument("--output-dir", default=None,
                        help="Output directory (default: webmap/data/)")
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else WEBMAP_DATA_DIR

    if args.layers == "all":
        layers = list(LAYER_QUERIES.keys())
    else:
        layers = [l.strip() for l in args.layers.split(",")]

    exported = export_all(layers, output_dir)
    logger.info(f"Exported {len(exported)} layers: {exported}")


if __name__ == "__main__":
    main()
