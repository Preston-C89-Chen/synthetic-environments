"""
Generate deterministic procedural clutter points on building rooftops.

Rules (from PRD):
  - Buildings with area_sqm > 500: 1-3 HVAC unit points
  - Buildings with height_m > 10: 1 rooftop antenna
  - All buildings: vents proportional to area (1 per 200 sqm)

Usage:
    python generate_clutter.py --buildings ../data/vectors/buildings.geojson --output ../data/vectors/clutter.geojson
"""

import argparse
import os

import geopandas as gpd
import numpy as np
from shapely.geometry import Point


def random_points_in_polygon(polygon, n: int, rng: np.random.Generator) -> list:
    """Generate n random points inside a polygon using rejection sampling."""
    points = []
    minx, miny, maxx, maxy = polygon.bounds
    max_attempts = n * 100

    attempts = 0
    while len(points) < n and attempts < max_attempts:
        x = rng.uniform(minx, maxx)
        y = rng.uniform(miny, maxy)
        p = Point(x, y)
        if polygon.contains(p):
            points.append(p)
        attempts += 1

    # Fallback: use representative point if rejection sampling fails
    while len(points) < n:
        points.append(polygon.representative_point())

    return points


def generate_clutter(buildings: gpd.GeoDataFrame, seed: int = 42) -> gpd.GeoDataFrame:
    """Generate procedural clutter points on building rooftops."""
    rng = np.random.default_rng(seed)
    clutter_points = []
    clutter_id = 0

    for _, bldg in buildings.iterrows():
        geom = bldg.geometry
        if geom is None or geom.is_empty:
            continue

        area = bldg.get("area_sqm", geom.area)
        height = bldg.get("height_m", 7.0)
        building_id = bldg.get("building_id", 0)

        # Rule 1: HVAC units for large buildings
        if area > 500:
            n_hvac = rng.integers(1, 4)  # 1-3
            points = random_points_in_polygon(geom, n_hvac, rng)
            for p in points:
                clutter_points.append({
                    "geometry": p,
                    "clutter_id": clutter_id,
                    "clutter_type": "hvac",
                    "building_id": building_id,
                    "height_m": height,
                })
                clutter_id += 1

        # Rule 2: Antenna for tall buildings
        if height > 10:
            p = geom.representative_point()
            clutter_points.append({
                "geometry": p,
                "clutter_id": clutter_id,
                "clutter_type": "antenna",
                "building_id": building_id,
                "height_m": height,
            })
            clutter_id += 1

        # Rule 3: Vents proportional to area (1 per 200 sqm, min 1)
        n_vents = max(1, int(area / 200))
        points = random_points_in_polygon(geom, n_vents, rng)
        for p in points:
            clutter_points.append({
                "geometry": p,
                "clutter_id": clutter_id,
                "clutter_type": "vent",
                "building_id": building_id,
                "height_m": height,
            })
            clutter_id += 1

    if not clutter_points:
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(clutter_points, crs=buildings.crs)
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Generate procedural rooftop clutter")
    parser.add_argument("--buildings", required=True, help="Building footprints GeoJSON")
    parser.add_argument("--output", default="../data/vectors/clutter.geojson", help="Output GeoJSON")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for reproducibility")
    args = parser.parse_args()

    buildings = gpd.read_file(args.buildings)
    print(f"Loaded {len(buildings)} buildings")

    gdf = generate_clutter(buildings, args.seed)

    if gdf.empty:
        print("No clutter generated.")
        return

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    gdf.to_file(args.output, driver="GeoJSON")

    counts = gdf["clutter_type"].value_counts()
    print(f"\nClutter generated: {len(gdf)} points")
    for ctype, count in counts.items():
        print(f"  {ctype}: {count}")
    print(f"Saved to: {args.output}")


if __name__ == "__main__":
    main()
