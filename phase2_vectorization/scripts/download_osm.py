"""
Download building footprints with height attributes from OpenStreetMap via Overpass API.

Usage:
    python download_osm.py
    python download_osm.py --bbox -122.40 37.57 -122.37 37.60 --output ../data/raw/osm/
"""

import argparse
import json
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import requests
from shapely.geometry import Polygon, MultiPolygon

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
DEFAULT_BBOX = [-122.40, 37.57, -122.37, 37.60]

# Default height estimates by building type (meters)
DEFAULT_HEIGHTS = {
    "commercial": 8.0,
    "industrial": 8.0,
    "warehouse": 7.0,
    "retail": 5.0,
    "residential": 6.0,
    "apartments": 12.0,
    "office": 15.0,
    "yes": 7.0,  # generic building tag
}


def query_overpass(bbox: list) -> dict:
    """Query Overpass API for buildings within bounding box."""
    # Overpass bbox format: south,west,north,east
    south, west, north, east = bbox[1], bbox[0], bbox[3], bbox[2]

    query = f"""
    [out:json][timeout:60];
    (
      way["building"]({south},{west},{north},{east});
      relation["building"]({south},{west},{north},{east});
    );
    out body;
    >;
    out skel qt;
    """

    print(f"Querying Overpass API for buildings in [{south},{west},{north},{east}]...")
    resp = requests.post(OVERPASS_URL, data={"data": query}, timeout=120)
    resp.raise_for_status()
    data = resp.json()

    elements = data.get("elements", [])
    nodes = {e["id"]: e for e in elements if e["type"] == "node"}
    ways = [e for e in elements if e["type"] == "way"]
    relations = [e for e in elements if e["type"] == "relation"]

    print(f"  Nodes: {len(nodes)}, Ways: {len(ways)}, Relations: {len(relations)}")
    return {"nodes": nodes, "ways": ways, "relations": relations}


def way_to_polygon(way: dict, nodes: dict) -> Polygon:
    """Convert an OSM way to a Shapely polygon."""
    coords = []
    for node_id in way.get("nodes", []):
        node = nodes.get(node_id)
        if node:
            coords.append((node["lon"], node["lat"]))
    if len(coords) >= 4:  # Minimum for a closed polygon
        return Polygon(coords)
    return None


def estimate_height(tags: dict, rng: np.random.Generator) -> float:
    """Estimate building height from OSM tags."""
    # Try explicit height tag first
    if "height" in tags:
        try:
            h = tags["height"].replace("m", "").strip()
            return float(h)
        except (ValueError, AttributeError):
            pass

    # Try building:levels
    if "building:levels" in tags:
        try:
            levels = int(tags["building:levels"])
            return levels * 3.5
        except (ValueError, TypeError):
            pass

    # Default estimate by building type with random variation
    building_type = tags.get("building", "yes")
    base_height = DEFAULT_HEIGHTS.get(building_type, 7.0)
    variation = rng.uniform(-2.0, 2.0)
    return max(3.0, base_height + variation)


def build_geodataframe(osm_data: dict, seed: int = 42) -> gpd.GeoDataFrame:
    """Convert OSM data to a GeoDataFrame with height attributes."""
    rng = np.random.default_rng(seed)
    nodes = osm_data["nodes"]
    ways = osm_data["ways"]

    features = []
    for way in ways:
        tags = way.get("tags", {})
        if "building" not in tags:
            continue

        polygon = way_to_polygon(way, nodes)
        if polygon is None or not polygon.is_valid:
            continue

        height = estimate_height(tags, rng)

        features.append({
            "geometry": polygon,
            "osm_id": way["id"],
            "building_type": tags.get("building", "yes"),
            "height_m": round(height, 1),
            "levels": tags.get("building:levels", None),
            "material": tags.get("building:material", None),
            "name": tags.get("name", None),
            "height_source": "osm" if ("height" in tags or "building:levels" in tags) else "estimated",
        })

    if not features:
        print("  No valid building polygons found!")
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(features, crs="EPSG:4326")

    # Compute area in square meters (project to UTM for metric)
    gdf_utm = gdf.to_crs("EPSG:26910")
    gdf["area_sqm"] = gdf_utm.geometry.area.round(1)

    return gdf


def main():
    parser = argparse.ArgumentParser(description="Download OSM building footprints")
    parser.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX,
                        help="Bounding box: min_lon min_lat max_lon max_lat")
    parser.add_argument("--output", default="../data/raw/osm/", help="Output directory")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for height estimation")
    args = parser.parse_args()

    osm_data = query_overpass(args.bbox)
    gdf = build_geodataframe(osm_data, args.seed)

    if gdf.empty:
        print("No buildings found. Try expanding the bounding box.")
        return

    os.makedirs(args.output, exist_ok=True)
    output_path = os.path.join(args.output, "buildings_osm.geojson")
    gdf.to_file(output_path, driver="GeoJSON")

    print(f"\n  Buildings: {len(gdf)}")
    print(f"  Height range: {gdf['height_m'].min():.1f}m - {gdf['height_m'].max():.1f}m")
    print(f"  Height sources: {gdf['height_source'].value_counts().to_dict()}")
    print(f"  Area range: {gdf['area_sqm'].min():.0f} - {gdf['area_sqm'].max():.0f} sqm")
    print(f"  Saved to: {output_path}")


if __name__ == "__main__":
    main()
