"""
Generate portfolio-quality visualizations of all Phase 2 vector layers.

Usage:
    python visualize_layers.py --vectors ../data/vectors/ --ndsm ../data/processed/ndsm.tif --output ../results/
"""

import argparse
import json
import os

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio


def plot_ndsm_heatmap(ndsm_path: str, output_path: str):
    """Render colorized nDSM elevation heatmap."""
    with rasterio.open(ndsm_path) as src:
        ndsm = src.read(1)

    fig, ax = plt.subplots(1, 1, figsize=(10, 10))
    im = ax.imshow(ndsm, cmap="terrain", vmin=0, vmax=max(ndsm.max(), 20))
    plt.colorbar(im, ax=ax, label="Height above ground (m)", shrink=0.7)
    ax.set_title("Normalized Digital Surface Model (nDSM)", fontsize=14, fontweight="bold")
    ax.set_axis_off()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  nDSM heatmap -> {output_path}")


def plot_vector_overlay(vectors_dir: str, ndsm_path: str, output_path: str):
    """Render all layers overlaid on nDSM."""
    fig, ax = plt.subplots(1, 1, figsize=(12, 12))

    # Background: nDSM grayscale
    if ndsm_path and os.path.exists(ndsm_path):
        with rasterio.open(ndsm_path) as src:
            ndsm = src.read(1)
            extent = [src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top]
            ax.imshow(ndsm, cmap="gray", extent=extent, alpha=0.5)

    # Buildings layer (blue)
    buildings_path = os.path.join(vectors_dir, "buildings.geojson")
    if os.path.exists(buildings_path):
        buildings = gpd.read_file(buildings_path)
        if not buildings.empty:
            # Match CRS if nDSM is in UTM
            if ndsm_path and os.path.exists(ndsm_path):
                with rasterio.open(ndsm_path) as src:
                    buildings = buildings.to_crs(src.crs)
            buildings.plot(ax=ax, facecolor="#4A90D9", edgecolor="white",
                          linewidth=0.8, alpha=0.6, label=f"Buildings ({len(buildings)})")

    # Vegetation layer (green)
    veg_path = os.path.join(vectors_dir, "vegetation.geojson")
    if os.path.exists(veg_path):
        veg = gpd.read_file(veg_path)
        if not veg.empty:
            if ndsm_path and os.path.exists(ndsm_path):
                with rasterio.open(ndsm_path) as src:
                    veg = veg.to_crs(src.crs)
            veg.plot(ax=ax, facecolor="#2ECC71", edgecolor="#27AE60",
                     linewidth=0.5, alpha=0.5, label=f"Vegetation ({len(veg)})")

    # Clutter layer (orange dots)
    clutter_path = os.path.join(vectors_dir, "clutter.geojson")
    if os.path.exists(clutter_path):
        clutter = gpd.read_file(clutter_path)
        if not clutter.empty:
            if ndsm_path and os.path.exists(ndsm_path):
                with rasterio.open(ndsm_path) as src:
                    clutter = clutter.to_crs(src.crs)

            markers = {"hvac": "s", "antenna": "^", "vent": "o"}
            colors = {"hvac": "#E67E22", "antenna": "#E74C3C", "vent": "#F39C12"}
            for ctype in clutter["clutter_type"].unique():
                subset = clutter[clutter["clutter_type"] == ctype]
                ax.scatter(subset.geometry.x, subset.geometry.y,
                          marker=markers.get(ctype, "o"), c=colors.get(ctype, "orange"),
                          s=20, alpha=0.8, label=f"{ctype} ({len(subset)})", edgecolors="black", linewidths=0.3)

    ax.legend(loc="upper right", fontsize=9, framealpha=0.9)
    ax.set_title("Phase 2: Feature Extraction & Vectorization", fontsize=14, fontweight="bold")
    ax.set_axis_off()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  Vector overlay -> {output_path}")


def generate_summary(vectors_dir: str, output_path: str):
    """Generate pipeline summary JSON."""
    summary = {}

    for name in ["buildings", "clutter", "vegetation"]:
        path = os.path.join(vectors_dir, f"{name}.geojson")
        if os.path.exists(path):
            gdf = gpd.read_file(path)
            info = {"count": len(gdf), "crs": str(gdf.crs)}
            if "height_m" in gdf.columns:
                info["height_range"] = [float(gdf["height_m"].min()), float(gdf["height_m"].max())]
            if "area_sqm" in gdf.columns:
                info["area_range"] = [float(gdf["area_sqm"].min()), float(gdf["area_sqm"].max())]
            if "clutter_type" in gdf.columns:
                info["by_type"] = gdf["clutter_type"].value_counts().to_dict()
            summary[name] = info

    with open(output_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"  Summary -> {output_path}")
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Visualize Phase 2 vector layers")
    parser.add_argument("--vectors", default="../data/vectors/", help="Vectors directory")
    parser.add_argument("--ndsm", default="../data/processed/ndsm.tif", help="nDSM GeoTIFF")
    parser.add_argument("--output", default="../results/", help="Output directory")
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    print("Generating visualizations...")

    if os.path.exists(args.ndsm):
        plot_ndsm_heatmap(args.ndsm, os.path.join(args.output, "ndsm_heatmap.png"))

    plot_vector_overlay(args.vectors, args.ndsm, os.path.join(args.output, "vector_overlay.png"))
    generate_summary(args.vectors, os.path.join(args.output, "pipeline_summary.json"))

    print("\nDone.")


if __name__ == "__main__":
    main()
