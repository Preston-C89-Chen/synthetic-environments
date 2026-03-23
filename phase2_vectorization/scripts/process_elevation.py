"""
Process elevation data: clip DEM to AOI, generate synthetic DSM from OSM buildings,
compute normalized DSM (nDSM = DSM - DTM).

Usage:
    python process_elevation.py --dtm ../data/raw/dtm/ --osm ../data/raw/osm/buildings_osm.geojson --output ../data/processed/
"""

import argparse
import glob
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.mask import mask
from rasterio.transform import from_bounds
from rasterio.warp import calculate_default_transform, reproject, Resampling
from scipy.ndimage import gaussian_filter
from shapely.geometry import box


def find_dtm(dtm_dir: str) -> str:
    """Find the DEM GeoTIFF in the directory."""
    patterns = ["*.tif", "*.tiff", "*.img"]
    for pat in patterns:
        files = glob.glob(os.path.join(dtm_dir, pat))
        if files:
            return files[0]
    raise FileNotFoundError(f"No raster files found in {dtm_dir}")


def clip_raster(src_path: str, bbox: list, output_path: str):
    """Clip a raster to a bounding box and save."""
    with rasterio.open(src_path) as src:
        # Create clip geometry in the raster's CRS
        from pyproj import Transformer
        transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
        left, bottom = transformer.transform(bbox[0], bbox[1])
        right, top = transformer.transform(bbox[2], bbox[3])
        clip_geom = box(left, bottom, right, top)

        out_image, out_transform = mask(src, [clip_geom], crop=True)
        out_meta = src.meta.copy()
        out_meta.update({
            "height": out_image.shape[1],
            "width": out_image.shape[2],
            "transform": out_transform,
        })

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with rasterio.open(output_path, "w", **out_meta) as dst:
            dst.write(out_image)

    print(f"  Clipped raster: {out_image.shape[2]}x{out_image.shape[1]} -> {output_path}")
    return output_path


def generate_synthetic_dsm(dtm_path: str, osm_path: str, output_path: str):
    """Generate a synthetic DSM by adding OSM building heights to the DTM."""
    buildings = gpd.read_file(osm_path)

    with rasterio.open(dtm_path) as dtm_src:
        dtm = dtm_src.read(1)
        transform = dtm_src.transform
        crs = dtm_src.crs
        meta = dtm_src.meta.copy()

        # Reproject buildings to raster CRS
        buildings_proj = buildings.to_crs(crs)

        # Create building height raster
        shapes = []
        for _, row in buildings_proj.iterrows():
            if row.geometry is not None and row.geometry.is_valid:
                shapes.append((row.geometry, row["height_m"]))

        if shapes:
            building_heights = rasterize(
                shapes,
                out_shape=dtm.shape,
                transform=transform,
                fill=0,
                dtype="float32",
            )
        else:
            building_heights = np.zeros_like(dtm, dtype="float32")

        # DSM = DTM + building heights
        dsm = dtm.astype("float32") + building_heights

        # Smooth building edges slightly
        mask_buildings = building_heights > 0
        dsm_smoothed = gaussian_filter(dsm, sigma=0.5)
        # Only smooth at building edges, keep interiors sharp
        edge_kernel = np.array([[0, 1, 0], [1, 0, 1], [0, 1, 0]])
        from scipy.ndimage import binary_dilation
        edge_mask = binary_dilation(mask_buildings) & ~mask_buildings
        dsm[edge_mask] = dsm_smoothed[edge_mask]

        meta.update({"dtype": "float32"})
        with rasterio.open(output_path, "w", **meta) as dst:
            dst.write(dsm, 1)

    print(f"  Synthetic DSM: {len(shapes)} buildings rasterized -> {output_path}")
    print(f"  Building height raster range: {building_heights[building_heights > 0].min():.1f} - {building_heights.max():.1f}m")
    return output_path


def compute_ndsm(dsm_path: str, dtm_path: str, output_path: str):
    """Compute normalized DSM (nDSM = DSM - DTM)."""
    with rasterio.open(dsm_path) as dsm_src, rasterio.open(dtm_path) as dtm_src:
        dsm = dsm_src.read(1).astype("float32")
        dtm = dtm_src.read(1).astype("float32")

        ndsm = dsm - dtm
        ndsm = np.clip(ndsm, 0, None)  # No negative heights

        meta = dsm_src.meta.copy()
        meta.update({"dtype": "float32"})
        with rasterio.open(output_path, "w", **meta) as dst:
            dst.write(ndsm, 1)

    print(f"  nDSM computed: range {ndsm.min():.1f} - {ndsm.max():.1f}m")
    print(f"  Pixels above 2.5m: {np.sum(ndsm > 2.5)} ({np.sum(ndsm > 2.5) / ndsm.size * 100:.1f}%)")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Process elevation data and compute nDSM")
    parser.add_argument("--dtm", required=True, help="DTM directory or GeoTIFF path")
    parser.add_argument("--osm", help="OSM buildings GeoJSON (for synthetic DSM)")
    parser.add_argument("--dsm", help="Real DSM GeoTIFF (if available)")
    parser.add_argument("--bbox", nargs=4, type=float, default=[-122.40, 37.57, -122.37, 37.60],
                        help="Bounding box for clipping")
    parser.add_argument("--output", default="../data/processed/", help="Output directory")
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    # Find DTM file
    dtm_path = args.dtm
    if os.path.isdir(dtm_path):
        dtm_path = find_dtm(dtm_path)
    print(f"DTM source: {dtm_path}")

    # Clip DTM to AOI
    dtm_clipped = os.path.join(args.output, "dtm_clipped.tif")
    print("\nClipping DTM to AOI...")
    clip_raster(dtm_path, args.bbox, dtm_clipped)

    # Generate or clip DSM
    dsm_clipped = os.path.join(args.output, "dsm_clipped.tif")
    if args.dsm:
        print("\nClipping real DSM...")
        clip_raster(args.dsm, args.bbox, dsm_clipped)
    elif args.osm:
        print("\nGenerating synthetic DSM from OSM buildings...")
        generate_synthetic_dsm(dtm_clipped, args.osm, dsm_clipped)
    else:
        print("ERROR: Provide either --dsm (real) or --osm (for synthetic DSM)")
        return

    # Compute nDSM
    ndsm_path = os.path.join(args.output, "ndsm.tif")
    print("\nComputing nDSM...")
    compute_ndsm(dsm_clipped, dtm_clipped, ndsm_path)

    print(f"\nDone. Outputs in {args.output}")


if __name__ == "__main__":
    main()
