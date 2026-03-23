"""
Extract vegetation canopy polygons from nDSM and OSM natural features.

Usage:
    python extract_vegetation.py --ndsm ../data/processed/ndsm.tif --buildings ../data/vectors/buildings.geojson --output ../data/vectors/vegetation.geojson
    python extract_vegetation.py --osm-bbox -122.40 37.57 -122.37 37.60 --output ../data/vectors/vegetation.geojson
"""

import argparse
import os

import geopandas as gpd
import numpy as np
import requests
import rasterio
from rasterio.features import rasterize, shapes
from scipy.ndimage import binary_opening, binary_dilation
from shapely.geometry import shape, Polygon


OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def extract_from_ndsm(ndsm_path: str, buildings_path: str, min_height: float = 1.5,
                      max_height: float = 25.0, min_area: float = 20.0) -> gpd.GeoDataFrame:
    """Extract vegetation from nDSM by excluding building footprints."""
    buildings = gpd.read_file(buildings_path)

    with rasterio.open(ndsm_path) as src:
        ndsm = src.read(1)
        transform = src.transform
        crs = src.crs

        # Create building mask
        buildings_proj = buildings.to_crs(crs)
        building_shapes = [(geom, 1) for geom in buildings_proj.geometry if geom is not None]
        building_mask = rasterize(building_shapes, out_shape=ndsm.shape,
                                 transform=transform, fill=0, dtype="uint8") if building_shapes else np.zeros_like(ndsm, dtype="uint8")

        # Vegetation = elevated pixels NOT in buildings
        veg_mask = (ndsm >= min_height) & (ndsm <= max_height) & (building_mask == 0)

        # Morphological cleanup
        struct = np.ones((3, 3))
        veg_mask = binary_opening(veg_mask, structure=struct, iterations=1)
        veg_mask = binary_dilation(veg_mask, structure=struct, iterations=1)

        # Polygonize
        veg_uint8 = veg_mask.astype(np.uint8)
        polygons = []
        for geom, value in shapes(veg_uint8, mask=veg_uint8, transform=transform):
            if value == 1:
                poly = shape(geom)
                if poly.is_valid and poly.area >= min_area:
                    poly = poly.simplify(2.0, preserve_topology=True)
                    mean_h = float(np.mean(ndsm[veg_mask & (rasterize(
                        [(poly, 1)], out_shape=ndsm.shape, transform=transform,
                        fill=0, dtype="uint8") == 1)])) if poly.area > 0 else 0
                    polygons.append({
                        "geometry": poly,
                        "canopy_height_m": round(mean_h, 1),
                        "area_sqm": round(poly.area, 1),
                    })

    if not polygons:
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(polygons, crs=crs)
    gdf["vegetation_id"] = range(len(gdf))
    return gdf


def extract_from_osm(bbox: list) -> gpd.GeoDataFrame:
    """Extract vegetation features from OSM as a fallback."""
    south, west, north, east = bbox[1], bbox[0], bbox[3], bbox[2]

    query = f"""
    [out:json][timeout:30];
    (
      way["natural"~"wood|tree_row|scrub"]({south},{west},{north},{east});
      way["landuse"~"forest|meadow|grass"]({south},{west},{north},{east});
      way["leisure"="park"]({south},{west},{north},{east});
    );
    out body;
    >;
    out skel qt;
    """

    resp = requests.post(OVERPASS_URL, data={"data": query}, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    elements = data.get("elements", [])
    nodes = {e["id"]: e for e in elements if e["type"] == "node"}
    ways = [e for e in elements if e["type"] == "way"]

    features = []
    for way in ways:
        coords = []
        for nid in way.get("nodes", []):
            node = nodes.get(nid)
            if node:
                coords.append((node["lon"], node["lat"]))
        if len(coords) >= 4:
            poly = Polygon(coords)
            if poly.is_valid:
                tags = way.get("tags", {})
                features.append({
                    "geometry": poly,
                    "canopy_height_m": 5.0,  # default estimate
                    "area_sqm": 0,  # computed after projection
                    "veg_type": tags.get("natural", tags.get("landuse", tags.get("leisure", "unknown"))),
                })

    if not features:
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(features, crs="EPSG:4326")
    gdf_utm = gdf.to_crs("EPSG:26910")
    gdf["area_sqm"] = gdf_utm.geometry.area.round(1)
    gdf["vegetation_id"] = range(len(gdf))
    return gdf


def main():
    parser = argparse.ArgumentParser(description="Extract vegetation polygons")
    parser.add_argument("--ndsm", help="nDSM GeoTIFF path")
    parser.add_argument("--buildings", help="Building footprints GeoJSON")
    parser.add_argument("--osm-bbox", nargs=4, type=float, help="Bbox for OSM fallback")
    parser.add_argument("--output", default="../data/vectors/vegetation.geojson", help="Output GeoJSON")
    args = parser.parse_args()

    if args.ndsm and args.buildings:
        print("Extracting vegetation from nDSM...")
        gdf = extract_from_ndsm(args.ndsm, args.buildings)
    elif args.osm_bbox:
        print("Extracting vegetation from OSM (fallback)...")
        gdf = extract_from_osm(args.osm_bbox)
    else:
        # Default: try OSM for the target area
        print("No nDSM provided, using OSM fallback for default bbox...")
        gdf = extract_from_osm([-122.40, 37.57, -122.37, 37.60])

    if gdf.empty:
        print("No vegetation features found.")
        return

    gdf = gdf.to_crs("EPSG:4326")
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    gdf.to_file(args.output, driver="GeoJSON")

    print(f"\nVegetation polygons: {len(gdf)}")
    print(f"  Area range: {gdf['area_sqm'].min():.0f} - {gdf['area_sqm'].max():.0f} sqm")
    print(f"  Saved to: {args.output}")


if __name__ == "__main__":
    main()
