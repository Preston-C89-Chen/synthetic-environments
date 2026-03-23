"""
Convert nDSM raster into clean building footprint polygons with attributes.

Usage:
    python vectorize_buildings.py --ndsm ../data/processed/ndsm.tif --output ../data/vectors/buildings.geojson
    python vectorize_buildings.py --ndsm ../data/processed/ndsm.tif --osm ../data/raw/osm/buildings_osm.geojson --output ../data/vectors/buildings.geojson
"""

import argparse
import os

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import shapes, rasterize
from scipy.ndimage import binary_opening, binary_fill_holes, label
from shapely.geometry import shape, Polygon, MultiPolygon
from shapely.ops import unary_union


def vectorize_ndsm(ndsm_path: str, threshold: float = 2.5, simplify_tolerance: float = 1.0,
                   min_area: float = 50.0) -> gpd.GeoDataFrame:
    """Extract building polygons from nDSM raster."""
    with rasterio.open(ndsm_path) as src:
        ndsm = src.read(1)
        transform = src.transform
        crs = src.crs

        # Step 1: Threshold
        mask = ndsm > threshold
        print(f"  Thresholded (>{threshold}m): {np.sum(mask)} pixels")

        # Step 2: Morphological cleanup
        struct = np.ones((3, 3))
        mask = binary_opening(mask, structure=struct, iterations=2)
        mask = binary_fill_holes(mask)
        print(f"  After morphological cleanup: {np.sum(mask)} pixels")

        # Step 3: Polygonize
        mask_uint8 = mask.astype(np.uint8)
        polygons = []
        for geom, value in shapes(mask_uint8, mask=mask_uint8, transform=transform):
            if value == 1:
                poly = shape(geom)
                if poly.is_valid:
                    polygons.append(poly)

        print(f"  Raw polygons: {len(polygons)}")

        # Step 4: Simplify (Douglas-Peucker)
        simplified = []
        for poly in polygons:
            s = poly.simplify(simplify_tolerance, preserve_topology=True)
            if s.is_valid and not s.is_empty:
                simplified.append(s)
        polygons = simplified
        print(f"  After simplification: {len(polygons)}")

        # Step 5: Filter by area
        polygons = [p for p in polygons if p.area >= min_area]
        print(f"  After area filter (>={min_area} sqm): {len(polygons)}")

        # Step 6: Compute attributes
        features = []
        for i, poly in enumerate(polygons):
            # Compute mean height within polygon
            poly_mask = rasterize(
                [(poly, 1)],
                out_shape=ndsm.shape,
                transform=transform,
                fill=0,
                dtype="uint8",
            )
            heights = ndsm[poly_mask == 1]
            mean_height = float(np.mean(heights)) if len(heights) > 0 else 0.0

            features.append({
                "geometry": poly,
                "building_id": i,
                "height_m": round(mean_height, 1),
                "area_sqm": round(poly.area, 1),
            })

    if not features:
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(features, crs=crs)
    return gdf


def add_centroids_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add centroid lat/lon in WGS84."""
    if gdf.crs and gdf.crs != "EPSG:4326":
        centroids_4326 = gdf.geometry.centroid.to_crs("EPSG:4326")
    else:
        centroids_4326 = gdf.geometry.centroid

    gdf["centroid_lon"] = centroids_4326.x.round(6)
    gdf["centroid_lat"] = centroids_4326.y.round(6)
    return gdf


def enrich_from_osm(gdf: gpd.GeoDataFrame, osm_path: str) -> gpd.GeoDataFrame:
    """Spatially join with OSM buildings to inherit attributes."""
    osm = gpd.read_file(osm_path)
    osm_proj = osm.to_crs(gdf.crs)

    joined = gpd.sjoin(gdf, osm_proj[["geometry", "building_type", "name", "material"]],
                       how="left", predicate="intersects")

    # Take first match for duplicates
    joined = joined[~joined.index.duplicated(keep="first")]

    # Merge columns
    for col in ["building_type", "name", "material"]:
        if col in joined.columns:
            gdf[col] = joined[col]

    return gdf


def main():
    parser = argparse.ArgumentParser(description="Vectorize buildings from nDSM")
    parser.add_argument("--ndsm", required=True, help="nDSM GeoTIFF path")
    parser.add_argument("--osm", help="OSM buildings GeoJSON for enrichment")
    parser.add_argument("--output", default="../data/vectors/buildings.geojson", help="Output GeoJSON")
    parser.add_argument("--threshold", type=float, default=2.5, help="Height threshold (meters)")
    parser.add_argument("--simplify", type=float, default=1.0, help="Simplification tolerance (meters)")
    parser.add_argument("--min-area", type=float, default=50.0, help="Minimum building area (sqm)")
    args = parser.parse_args()

    print("Vectorizing buildings from nDSM...")
    gdf = vectorize_ndsm(args.ndsm, args.threshold, args.simplify, args.min_area)

    if gdf.empty:
        print("No buildings found. Try lowering --threshold or --min-area.")
        return

    # Add centroid coordinates
    gdf = add_centroids_wgs84(gdf)

    # Optional OSM enrichment
    if args.osm:
        print("\nEnriching with OSM attributes...")
        gdf = enrich_from_osm(gdf, args.osm)

    # Reproject to WGS84 for output
    gdf = gdf.to_crs("EPSG:4326")

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    gdf.to_file(args.output, driver="GeoJSON")

    print(f"\nBuildings extracted: {len(gdf)}")
    print(f"  Height range: {gdf['height_m'].min():.1f} - {gdf['height_m'].max():.1f}m")
    print(f"  Area range: {gdf['area_sqm'].min():.0f} - {gdf['area_sqm'].max():.0f} sqm")
    print(f"  Saved to: {args.output}")


if __name__ == "__main__":
    main()
