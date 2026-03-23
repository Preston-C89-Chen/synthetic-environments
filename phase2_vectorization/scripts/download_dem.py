"""
Download USGS 3DEP 1m DEM tiles from the TNM API for the target area.

Usage:
    python download_dem.py
    python download_dem.py --bbox -122.40 37.57 -122.37 37.60 --output ../data/raw/dtm/
"""

import argparse
import os
from pathlib import Path

import requests
import rasterio

TNM_API = "https://tnmaccess.nationalmap.gov/api/v1/products"
DEFAULT_BBOX = [-122.40, 37.57, -122.37, 37.60]


def search_dem(bbox: list, dataset: str = "Digital Elevation Model (DEM) 1 meter", max_items: int = 10):
    """Search USGS TNM for DEM products covering the bounding box."""
    params = {
        "datasets": dataset,
        "bbox": f"{bbox[0]},{bbox[2]},{bbox[1]},{bbox[3]}",  # TNM: minX,minY,maxX,maxY
        "prodFormats": "GeoTIFF",
        "max": max_items,
    }
    print(f"Querying TNM API for '{dataset}'...")
    resp = requests.get(TNM_API, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    items = data.get("items", [])
    print(f"Found {len(items)} products")
    for item in items:
        print(f"  {item.get('title', 'N/A')} | {item.get('format', 'N/A')} | {item.get('sizeInBytes', 0) // 1024 // 1024}MB")
    return items


def download_file(url: str, output_dir: str, filename: str = None):
    """Download a file with progress reporting."""
    os.makedirs(output_dir, exist_ok=True)
    if filename is None:
        filename = url.split("/")[-1].split("?")[0]
    output_path = os.path.join(output_dir, filename)

    if os.path.exists(output_path):
        print(f"  Already exists: {filename}")
        return output_path

    print(f"  Downloading {filename}...")
    resp = requests.get(url, stream=True, timeout=120)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    downloaded = 0

    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                pct = downloaded / total * 100
                print(f"\r  Progress: {pct:.1f}% ({downloaded // 1024 // 1024}MB)", end="", flush=True)

    print(f"\n  Saved: {output_path} ({os.path.getsize(output_path) // 1024 // 1024}MB)")
    return output_path


def inspect_raster(path: str):
    """Print raster metadata."""
    with rasterio.open(path) as src:
        print(f"  Size: {src.width}x{src.height}")
        print(f"  CRS: {src.crs}")
        print(f"  Bounds: {src.bounds}")
        print(f"  Resolution: {src.res}")
        print(f"  Bands: {src.count}, dtype: {src.dtypes[0]}")


def main():
    parser = argparse.ArgumentParser(description="Download USGS 3DEP DEM tiles")
    parser.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX,
                        help="Bounding box: min_lon min_lat max_lon max_lat")
    parser.add_argument("--output", default="../data/raw/dtm/", help="Output directory")
    parser.add_argument("--dataset", default="Digital Elevation Model (DEM) 1 meter",
                        help="TNM dataset name")
    args = parser.parse_args()

    items = search_dem(args.bbox, args.dataset)

    if not items:
        print("No DEM products found. Trying 1/3 arc-second fallback...")
        items = search_dem(args.bbox, "National Elevation Dataset (NED) 1/3 arc-second")

    if not items:
        print("No DEM data available for this area.")
        return

    # Download the first available product
    item = items[0]
    url = item.get("downloadURL") or item.get("previewGraphicURL")
    if not url:
        print(f"No download URL for: {item.get('title')}")
        return

    path = download_file(url, args.output)
    if path.endswith(".tif") or path.endswith(".tiff"):
        print("\nRaster info:")
        inspect_raster(path)


if __name__ == "__main__":
    main()
