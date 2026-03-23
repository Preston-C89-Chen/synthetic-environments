"""
Tile large satellite imagery into 512x512 patches for annotation and training.

Usage:
    python tile_imagery.py --input ../data/raw/image.tif --output ../data/tiles/ --size 512 --overlap 64
"""

import argparse
import os
from pathlib import Path

import cv2
import numpy as np


def tile_image(image_path: str, output_dir: str, tile_size: int = 512, overlap: int = 64):
    """Split a large image into overlapping tiles."""
    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {image_path}")

    h, w = img.shape[:2]
    stride = tile_size - overlap
    os.makedirs(output_dir, exist_ok=True)

    stem = Path(image_path).stem
    tile_count = 0

    for y in range(0, h, stride):
        for x in range(0, w, stride):
            # Extract tile, padding if necessary at edges
            tile = img[y : y + tile_size, x : x + tile_size]
            th, tw = tile.shape[:2]

            if th < tile_size or tw < tile_size:
                padded = np.zeros((tile_size, tile_size, 3), dtype=np.uint8)
                padded[:th, :tw] = tile
                tile = padded

            tile_name = f"{stem}_y{y:05d}_x{x:05d}.png"
            cv2.imwrite(os.path.join(output_dir, tile_name), tile)
            tile_count += 1

    print(f"Generated {tile_count} tiles ({tile_size}x{tile_size}, overlap={overlap}) in {output_dir}")
    return tile_count


def main():
    parser = argparse.ArgumentParser(description="Tile satellite imagery for annotation")
    parser.add_argument("--input", required=True, help="Path to input image (GeoTIFF or PNG)")
    parser.add_argument("--output", default="../data/tiles/", help="Output directory for tiles")
    parser.add_argument("--size", type=int, default=512, help="Tile size in pixels")
    parser.add_argument("--overlap", type=int, default=64, help="Overlap between tiles in pixels")
    args = parser.parse_args()

    tile_image(args.input, args.output, args.size, args.overlap)


if __name__ == "__main__":
    main()
