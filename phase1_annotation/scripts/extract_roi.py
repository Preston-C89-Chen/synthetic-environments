"""
Extract regions of interest from GeoTIFF by geographic coordinates.
Targets specific areas: SFO airport, port/industrial coastline, bay shipping lanes.

Usage:
    python extract_roi.py --input ../data/raw/ --output ../data/tiles/roi/
"""

import argparse
import os
from pathlib import Path

import cv2
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.windows import from_bounds, Window


# Regions of interest (name, min_lon, min_lat, max_lon, max_lat)
# These target areas likely to contain our 3 annotation classes
ROIS = [
    # SFO Airport - runways, taxiways, parked aircraft
    ("sfo_runway_north", -122.385, 37.614, -122.370, 37.622),
    ("sfo_runway_south", -122.390, 37.607, -122.375, 37.615),
    ("sfo_terminals", -122.395, 37.613, -122.383, 37.620),
    ("sfo_apron_east", -122.378, 37.610, -122.368, 37.618),
    # Port/Industrial coastline - cranes, docks, vessels
    ("oyster_point_marina", -122.380, 37.592, -122.370, 37.600),
    ("sierra_point", -122.375, 37.585, -122.365, 37.593),
    ("ssf_industrial", -122.395, 37.645, -122.380, 37.655),
    # Bay waters - shipping lanes near SFO
    ("bay_approach_1", -122.370, 37.600, -122.355, 37.610),
    ("bay_approach_2", -122.365, 37.590, -122.350, 37.600),
    ("bay_north", -122.370, 37.615, -122.355, 37.625),
    # Additional industrial/port areas
    ("ssf_coastline_south", -122.385, 37.570, -122.370, 37.580),
    ("brisbane_industrial", -122.400, 37.680, -122.385, 37.690),
]


def extract_roi_from_tif(tif_path: str, roi: tuple, output_dir: str, tile_size: int = 512) -> list:
    """Extract tiles from a GeoTIFF for a given ROI bounding box."""
    name, min_lon, min_lat, max_lon, max_lat = roi
    results = []

    with rasterio.open(tif_path) as src:
        try:
            # Transform lat/lon (EPSG:4326) to the raster's CRS
            transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
            left, bottom = transformer.transform(min_lon, min_lat)
            right, top = transformer.transform(max_lon, max_lat)
            window = from_bounds(left, bottom, right, top, src.transform)
        except Exception as e:
            return results  # ROI doesn't overlap this scene

        # Check if window overlaps the raster
        col_off = max(0, int(window.col_off))
        row_off = max(0, int(window.row_off))
        width = min(int(window.width), src.width - col_off)
        height = min(int(window.height), src.height - row_off)

        if width < 100 or height < 100:
            return results  # Too small overlap

        window = Window(col_off, row_off, width, height)

        # Read RGB bands
        data = src.read([1, 2, 3], window=window)  # (3, H, W)
        img = np.transpose(data, (1, 2, 0))  # (H, W, 3)

        if img.dtype != np.uint8:
            img = ((img - img.min()) / max(img.max() - img.min(), 1) * 255).astype(np.uint8)

        # Convert RGB to BGR for OpenCV
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

        h, w = img.shape[:2]

        # Tile the ROI into 512x512 patches
        stride = tile_size
        tile_idx = 0
        for y in range(0, h, stride):
            for x in range(0, w, stride):
                tile = img[y:y + tile_size, x:x + tile_size]
                th, tw = tile.shape[:2]

                # Skip tiles that are too small (< 50% coverage)
                if th < tile_size * 0.5 or tw < tile_size * 0.5:
                    continue

                # Pad if needed
                if th < tile_size or tw < tile_size:
                    padded = np.zeros((tile_size, tile_size, 3), dtype=np.uint8)
                    padded[:th, :tw] = tile
                    tile = padded

                # Skip nearly-black tiles (padding artifacts)
                if tile.mean() < 10:
                    continue

                tile_name = f"{name}_{tile_idx:03d}.png"
                tile_path = os.path.join(output_dir, tile_name)
                cv2.imwrite(tile_path, tile)
                results.append(tile_path)
                tile_idx += 1

    return results


def main():
    parser = argparse.ArgumentParser(description="Extract ROI tiles from GeoTIFFs")
    parser.add_argument("--input", default="../data/raw/", help="Directory containing GeoTIFFs")
    parser.add_argument("--output", default="../data/tiles/roi/", help="Output directory for ROI tiles")
    parser.add_argument("--size", type=int, default=512, help="Tile size")
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    tif_files = list(Path(args.input).glob("*.tif"))
    print(f"Found {len(tif_files)} GeoTIFF files")

    for tif_path in tif_files:
        print(f"\nProcessing: {tif_path.name}")
        with rasterio.open(str(tif_path)) as src:
            bounds = src.bounds
            print(f"  Bounds: {bounds.left:.4f}, {bounds.bottom:.4f} -> {bounds.right:.4f}, {bounds.top:.4f}")
            print(f"  Size: {src.width}x{src.height}, CRS: {src.crs}")

    total_tiles = 0
    for roi in ROIS:
        roi_name = roi[0]
        roi_tiles = []
        for tif_path in tif_files:
            tiles = extract_roi_from_tif(str(tif_path), roi, args.output, args.size)
            roi_tiles.extend(tiles)

        if roi_tiles:
            print(f"  {roi_name}: {len(roi_tiles)} tiles")
            total_tiles += len(roi_tiles)

    print(f"\nTotal ROI tiles extracted: {total_tiles}")


if __name__ == "__main__":
    main()
