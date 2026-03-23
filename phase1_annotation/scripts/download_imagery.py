"""
Download NAIP satellite imagery for the SFO approach corridor
from Microsoft Planetary Computer (free, no auth required).

NAIP = National Agriculture Imagery Program, ~0.6m/px resolution, 4-band (RGBIR).

Usage:
    python download_imagery.py
    python download_imagery.py --bbox -122.42 37.58 -122.35 37.63 --output ../data/raw/
"""

import argparse
import os
from pathlib import Path

import numpy as np
import requests
from pystac_client import Client

# SFO approach corridor - South San Francisco industrial coastline & bay
# Covers: SFO runways, port of SF, industrial buildings, bay waters
DEFAULT_BBOX = [-122.42, 37.58, -122.35, 37.63]

STAC_API = "https://planetarycomputer.microsoft.com/api/stac/v1"


def search_naip(bbox: list, max_items: int = 5):
    """Search for NAIP imagery covering the bounding box."""
    client = Client.open(STAC_API)

    search = client.search(
        collections=["naip"],
        bbox=bbox,
        max_items=max_items,
        sortby=["-properties.datetime"],  # most recent first
    )

    items = list(search.items())
    print(f"Found {len(items)} NAIP scenes")

    for item in items:
        print(f"  {item.id} | {item.datetime} | {item.bbox}")

    return items


def download_item(item, output_dir: str):
    """Download the visual (RGB) asset from a NAIP STAC item."""
    os.makedirs(output_dir, exist_ok=True)

    # NAIP items have 'image' asset (full resolution GeoTIFF)
    asset_key = "image"
    if asset_key not in item.assets:
        # Try alternate key
        asset_key = list(item.assets.keys())[0]
        print(f"  Using asset key: {asset_key}")

    asset = item.assets[asset_key]
    url = asset.href

    # Some planetary computer assets need signing
    try:
        import planetary_computer as pc
        url = pc.sign(asset).href
    except ImportError:
        # Try unsigned URL — works for many NAIP assets
        pass

    filename = f"{item.id}.tif"
    output_path = os.path.join(output_dir, filename)

    if os.path.exists(output_path):
        print(f"  Already downloaded: {filename}")
        return output_path

    print(f"  Downloading {filename} from {url[:80]}...")
    response = requests.get(url, stream=True, timeout=120)
    response.raise_for_status()

    total = int(response.headers.get("content-length", 0))
    downloaded = 0

    with open(output_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                pct = downloaded / total * 100
                print(f"\r  Progress: {pct:.1f}% ({downloaded // 1024 // 1024}MB)", end="", flush=True)

    print(f"\n  Saved to {output_path} ({os.path.getsize(output_path) // 1024 // 1024}MB)")
    return output_path


def extract_rgb_preview(tif_path: str, output_dir: str):
    """Extract an RGB preview PNG from the GeoTIFF for quick inspection."""
    import rasterio
    from rasterio.windows import Window

    with rasterio.open(tif_path) as src:
        print(f"  Raster info: {src.width}x{src.height}, {src.count} bands, CRS={src.crs}")

        # Read a center crop for preview (full image may be huge)
        w, h = src.width, src.height
        crop_size = min(2048, w, h)
        x_off = (w - crop_size) // 2
        y_off = (h - crop_size) // 2
        window = Window(x_off, y_off, crop_size, crop_size)

        # Read RGB bands (NAIP is typically RGBIR, bands 1-3 are RGB)
        rgb = src.read([1, 2, 3], window=window)  # shape: (3, H, W)
        rgb = np.transpose(rgb, (1, 2, 0))  # (H, W, 3)

        # Normalize to 0-255 if needed
        if rgb.dtype != np.uint8:
            rgb = ((rgb - rgb.min()) / (rgb.max() - rgb.min()) * 255).astype(np.uint8)

    import cv2
    preview_path = os.path.join(output_dir, Path(tif_path).stem + "_preview.png")
    cv2.imwrite(preview_path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    print(f"  Preview saved to {preview_path}")
    return preview_path


def main():
    parser = argparse.ArgumentParser(description="Download NAIP imagery for SFO corridor")
    parser.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX,
                        help="Bounding box: min_lon min_lat max_lon max_lat")
    parser.add_argument("--output", default="../data/raw/", help="Output directory")
    parser.add_argument("--max-items", type=int, default=3, help="Max NAIP scenes to find")
    parser.add_argument("--preview", action="store_true", default=True, help="Generate RGB preview")
    args = parser.parse_args()

    print(f"Searching NAIP for bbox: {args.bbox}")
    items = search_naip(args.bbox, args.max_items)

    if not items:
        print("No NAIP imagery found for this area. Try expanding the bounding box.")
        return

    # Download the most recent scene
    item = items[0]
    print(f"\nDownloading most recent: {item.id} ({item.datetime})")
    tif_path = download_item(item, args.output)

    if args.preview:
        print("\nGenerating RGB preview...")
        extract_rgb_preview(tif_path, args.output)


if __name__ == "__main__":
    main()
