"""
Score and rank tiles by visual complexity to find the best candidates for annotation.
Filters out water-only and empty tiles, ranks by edge density and color variance.

Usage:
    python select_tiles.py --input ../data/tiles/scene1/ --output ../data/tiles/selected/ --top 30
"""

import argparse
import os
import shutil
from pathlib import Path

import cv2
import numpy as np


def score_tile(image_path: str) -> dict:
    """Score a tile by visual complexity metrics."""
    img = cv2.imread(image_path)
    if img is None:
        return {"path": image_path, "score": 0, "edge_density": 0, "color_std": 0, "is_water": True}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Edge density (Canny)
    edges = cv2.Canny(gray, 50, 150)
    edge_density = np.sum(edges > 0) / edges.size

    # Color variance (high = diverse content, low = uniform water/sky)
    color_std = np.mean([img[:, :, c].std() for c in range(3)])

    # Brightness (very dark or very bright = likely padding or sky)
    mean_brightness = gray.mean()

    # Water detection: low edge density + blue-green dominant + low variance
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # Water tends to be in hue range 80-130 (blue-green) with low saturation
    water_mask = (hsv[:, :, 0] > 80) & (hsv[:, :, 0] < 130) & (hsv[:, :, 1] < 80)
    water_ratio = np.sum(water_mask) / water_mask.size

    is_water = water_ratio > 0.6 and edge_density < 0.02

    # Combined score (higher = more interesting for annotation)
    score = edge_density * 100 + color_std * 0.5
    if is_water:
        score *= 0.1  # Penalize water tiles
    if mean_brightness < 20 or mean_brightness > 240:
        score *= 0.1  # Penalize blank tiles

    return {
        "path": image_path,
        "score": round(score, 3),
        "edge_density": round(edge_density, 4),
        "color_std": round(color_std, 2),
        "water_ratio": round(water_ratio, 3),
        "is_water": is_water,
    }


def select_tiles(input_dir: str, output_dir: str, top_n: int):
    """Score all tiles and copy the top N to output directory."""
    tiles = list(Path(input_dir).glob("*.png"))
    print(f"Scoring {len(tiles)} tiles...")

    scores = []
    for i, tile_path in enumerate(tiles):
        result = score_tile(str(tile_path))
        scores.append(result)
        if (i + 1) % 100 == 0:
            print(f"  Scored {i + 1}/{len(tiles)}")

    # Sort by score descending
    scores.sort(key=lambda x: x["score"], reverse=True)

    # Report stats
    water_count = sum(1 for s in scores if s["is_water"])
    print(f"\nResults: {water_count} water tiles, {len(scores) - water_count} land/structure tiles")
    print(f"\nTop {top_n} tiles by complexity:")

    os.makedirs(output_dir, exist_ok=True)

    for i, s in enumerate(scores[:top_n]):
        name = Path(s["path"]).name
        print(f"  {i+1:3d}. {name} | score={s['score']:.3f} edges={s['edge_density']:.4f} color_std={s['color_std']:.1f}")
        shutil.copy2(s["path"], os.path.join(output_dir, name))

    print(f"\nCopied top {top_n} tiles to {output_dir}")


def main():
    parser = argparse.ArgumentParser(description="Select best tiles for annotation")
    parser.add_argument("--input", required=True, help="Directory of tiles to score")
    parser.add_argument("--output", default="../data/tiles/selected/", help="Output directory for selected tiles")
    parser.add_argument("--top", type=int, default=30, help="Number of top tiles to select")
    args = parser.parse_args()

    select_tiles(args.input, args.output, args.top)


if __name__ == "__main__":
    main()
