"""
Curate final annotation set from ROI tiles.
Filters out water-only, padded (black), and low-content tiles.
Produces a clean set ready for Label Studio import.

Usage:
    python curate_tiles.py --input ../data/tiles/roi/ --output ../data/tiles/annotate/
"""

import argparse
import os
import shutil
from pathlib import Path

import cv2
import numpy as np


def is_good_tile(image_path: str) -> dict:
    """Evaluate if a tile has annotatable content."""
    img = cv2.imread(image_path)
    if img is None:
        return {"keep": False, "reason": "unreadable"}

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Reject tiles with >20% black padding
    black_ratio = np.sum(gray < 5) / gray.size
    if black_ratio > 0.2:
        return {"keep": False, "reason": "padding"}

    # Reject pure water (low edge density + blue-green dominant)
    edges = cv2.Canny(gray, 50, 150)
    edge_density = np.sum(edges > 0) / edges.size
    color_std = np.mean([img[:, :, c].std() for c in range(3)])

    if edge_density < 0.015 and color_std < 25:
        return {"keep": False, "reason": "water/empty"}

    return {
        "keep": True,
        "edge_density": round(edge_density, 4),
        "color_std": round(color_std, 1),
    }


def curate(input_dir: str, output_dir: str):
    """Filter and copy good tiles to annotation directory."""
    os.makedirs(output_dir, exist_ok=True)

    tiles = sorted(Path(input_dir).glob("*.png"))
    kept = 0
    rejected = {"padding": 0, "water/empty": 0, "unreadable": 0}

    for tile in tiles:
        result = is_good_tile(str(tile))
        if result["keep"]:
            shutil.copy2(str(tile), os.path.join(output_dir, tile.name))
            kept += 1
        else:
            rejected[result["reason"]] = rejected.get(result["reason"], 0) + 1

    print(f"Curated {kept}/{len(tiles)} tiles")
    print(f"Rejected: {rejected}")
    print(f"Output: {output_dir}")


def main():
    parser = argparse.ArgumentParser(description="Curate tiles for annotation")
    parser.add_argument("--input", default="../data/tiles/roi/", help="ROI tiles directory")
    parser.add_argument("--output", default="../data/tiles/annotate/", help="Output directory")
    args = parser.parse_args()

    curate(args.input, args.output)


if __name__ == "__main__":
    main()
