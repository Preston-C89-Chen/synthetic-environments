"""
Export PostGIS data to static GeoJSON files for the Leaflet web map.

Layers:
    - parcels: parcel boundaries with assessed values
    - zoning: zoning district boundaries
    - land_use: General Plan land use designations
    - buildings: OSM building footprints
    - transit_stops: VTA stops
    - roads: OSM road network
    - analysis_clusters: LISA cluster assignments
    - intensity_scores: GWR development intensity

Usage:
    python export_webmap.py
    python export_webmap.py --layers parcels,buildings,transit_stops
"""

import argparse
import logging
from pathlib import Path

from config import WEBMAP_DATA_DIR
from db import postgis_to_gdf

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

LAYER_QUERIES = {
    "parcels": """
        SELECT apn, site_address, situs_city, situs_zip,
               ST_Simplify(geometry, 0.00005) AS geometry
        FROM parcels
        WHERE geometry IS NOT NULL
    """,
    "zoning": """
        SELECT zone_code, zone_name, description,
               ST_Simplify(geometry, 0.00005) AS geometry
        FROM zoning_districts
        WHERE geometry IS NOT NULL
    """,
    "land_use": """
        SELECT lu_code, lu_designation, description,
               ST_Simplify(geometry, 0.00005) AS geometry
        FROM land_use
        WHERE geometry IS NOT NULL
    """,
    "buildings": """
        SELECT osm_id, building_type, name, levels,
               geometry
        FROM buildings
        WHERE geometry IS NOT NULL
    """,
    "transit_stops": """
        SELECT stop_id, stop_name, geometry
        FROM transit_stops
        WHERE geometry IS NOT NULL
    """,
    "roads": """
        SELECT osm_id, road_name, highway_type, lanes,
               geometry
        FROM roads
        WHERE geometry IS NOT NULL
    """,
    "analysis_clusters": """
        SELECT apn, score AS lisa_score, cluster_label, p_value, geometry
        FROM mv_parcel_analysis
        WHERE analysis_type = 'morans_i'
          AND geometry IS NOT NULL
    """,
    "intensity_scores": """
        SELECT apn, score AS intensity, cluster_label AS intensity_level,
               geometry
        FROM mv_parcel_analysis
        WHERE analysis_type = 'gwr'
          AND geometry IS NOT NULL
    """,
}


def export_geojson(layer_name: str, query: str, output_dir: Path) -> Path:
    """Export a single PostGIS query to a GeoJSON file."""
    logger.info(f"Exporting {layer_name}...")
    try:
        gdf = postgis_to_gdf(query)
    except Exception as e:
        logger.warning(f"  Skipping {layer_name}: {e}")
        return None

    if gdf.empty:
        logger.warning(f"  {layer_name}: no data returned")
        return None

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
