"""
Calculate Moran's I spatial autocorrelation on commercial vacancy data.

Proves or disproves the "contagion hypothesis": do vacant storefronts
cluster together more than expected by random chance?

Computes both Global Moran's I (summary statistic) and Local Moran's I
(LISA clusters: HH, HL, LH, LL per parcel). Writes results back to
the analysis_results table in PostGIS.

Usage:
    python analyze_morans.py
    python analyze_morans.py --weight-type distance --distance-band 400
    python analyze_morans.py --weight-type queen
"""

import argparse
import json
import logging
import sys

import geopandas as gpd
import numpy as np
from libpysal.weights import Queen, DistanceBand
from esda.moran import Moran, Moran_Local

from config import RESULTS_DIR, SF_PROJECTED_SRID
from db import get_engine, postgis_to_gdf, execute_sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

VACANCY_QUERY = """
SELECT
    p.blklot,
    ST_Centroid(p.geometry) AS geometry,
    CASE WHEN UPPER(cv.vacant) = 'YES' THEN 1 ELSE 0 END AS vacant_binary
FROM parcels p
INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
WHERE p.active = TRUE
  AND p.geometry IS NOT NULL
"""


def build_vacancy_gdf() -> gpd.GeoDataFrame:
    """
    Query PostGIS for parcel centroids joined with vacancy binary indicator.

    Returns:
        GeoDataFrame with columns: blklot, geometry (Point), vacant_binary.
    """
    logger.info("Querying parcels + vacancies from PostGIS...")
    gdf = postgis_to_gdf(VACANCY_QUERY)
    logger.info(f"  {len(gdf)} parcel-vacancy records loaded")
    logger.info(f"  Vacancy rate: {gdf['vacant_binary'].mean():.3f}")
    return gdf


def compute_global_morans(gdf: gpd.GeoDataFrame, weights_type: str,
                          distance_band: float) -> dict:
    """
    Compute Global Moran's I statistic.

    Args:
        gdf: GeoDataFrame with vacant_binary and projected geometry.
        weights_type: 'queen' or 'distance'.
        distance_band: Radius in meters for distance-band weights.

    Returns:
        Dict with I, EI, p_value, z_score, num_observations.
    """
    gdf_proj = gdf.to_crs(epsg=SF_PROJECTED_SRID)

    logger.info(f"Building spatial weights (type={weights_type}, band={distance_band}m)")
    if weights_type == "queen":
        w = Queen.from_dataframe(gdf_proj)
    else:
        # Convert meters to feet (SRID 2227 uses feet)
        band_ft = distance_band / 0.3048
        w = DistanceBand.from_dataframe(gdf_proj, threshold=band_ft)

    w.transform = "r"  # row-standardize
    logger.info(f"  Mean neighbors: {w.mean_neighbors:.1f}")

    mi = Moran(gdf_proj["vacant_binary"].values, w, permutations=999)

    result = {
        "I": float(mi.I),
        "EI": float(mi.EI),
        "p_value": float(mi.p_sim),
        "z_score": float(mi.z_sim),
        "num_observations": int(mi.n),
    }
    logger.info(f"  Global Moran's I = {result['I']:.4f} (p={result['p_value']:.4f})")
    return result


def compute_local_morans(gdf: gpd.GeoDataFrame, weights_type: str,
                         distance_band: float) -> gpd.GeoDataFrame:
    """
    Compute Local Moran's I (LISA) per parcel.

    Returns GeoDataFrame with added columns:
        lisa_score, lisa_pvalue, cluster_label (HH/HL/LH/LL/not_sig).
    """
    gdf_proj = gdf.to_crs(epsg=SF_PROJECTED_SRID)

    if weights_type == "queen":
        w = Queen.from_dataframe(gdf_proj)
    else:
        band_ft = distance_band / 0.3048
        w = DistanceBand.from_dataframe(gdf_proj, threshold=band_ft)
    w.transform = "r"

    logger.info("Computing Local Moran's I (LISA)...")
    lisa = Moran_Local(gdf_proj["vacant_binary"].values, w, permutations=999)

    # Quadrant labels: 1=HH, 2=LH, 3=LL, 4=HL
    labels = {1: "HH", 2: "LH", 3: "LL", 4: "HL"}
    sig_threshold = 0.05

    gdf["lisa_score"] = lisa.Is
    gdf["lisa_pvalue"] = lisa.p_sim
    gdf["cluster_label"] = [
        labels.get(q, "not_sig") if p < sig_threshold else "not_sig"
        for q, p in zip(lisa.q, lisa.p_sim)
    ]

    sig_count = (gdf["cluster_label"] != "not_sig").sum()
    logger.info(f"  {sig_count} significant clusters out of {len(gdf)} parcels")
    for label in ["HH", "HL", "LH", "LL"]:
        n = (gdf["cluster_label"] == label).sum()
        if n > 0:
            logger.info(f"    {label}: {n}")

    return gdf


def write_results_to_db(gdf: gpd.GeoDataFrame):
    """Insert LISA results into analysis_results table."""
    engine = get_engine()

    # Clear previous morans results
    execute_sql("DELETE FROM analysis_results WHERE analysis_type = 'morans_i'")

    # Prepare insert data
    records = []
    for _, row in gdf.iterrows():
        records.append({
            "blklot": row["blklot"],
            "analysis_type": "morans_i",
            "score": float(row["lisa_score"]) if np.isfinite(row["lisa_score"]) else None,
            "cluster_label": row["cluster_label"],
            "p_value": float(row["lisa_pvalue"]) if np.isfinite(row["lisa_pvalue"]) else None,
        })

    import pandas as pd
    df = pd.DataFrame(records)
    df.to_sql("analysis_results", engine, if_exists="append", index=False)
    logger.info(f"Wrote {len(df)} LISA results to analysis_results table")


def main():
    parser = argparse.ArgumentParser(
        description="Run Moran's I spatial autocorrelation on vacancy data"
    )
    parser.add_argument("--weight-type", choices=["queen", "distance"],
                        default="distance",
                        help="Spatial weights: queen contiguity or distance band")
    parser.add_argument("--distance-band", type=float, default=400.0,
                        help="Distance band radius in meters (default: 400)")
    parser.add_argument("--output", default=None,
                        help="Path for JSON report (default: results/morans_report.json)")
    args = parser.parse_args()

    gdf = build_vacancy_gdf()
    if gdf.empty:
        logger.error("No vacancy data found. Run ingestion first.")
        sys.exit(1)

    # Global Moran's I
    global_result = compute_global_morans(gdf, args.weight_type, args.distance_band)

    # Local Moran's I (LISA)
    gdf = compute_local_morans(gdf, args.weight_type, args.distance_band)

    # Write to database
    write_results_to_db(gdf)

    # Save report
    report = {
        "global_morans_i": global_result,
        "parameters": {
            "weight_type": args.weight_type,
            "distance_band_m": args.distance_band,
        },
        "cluster_summary": gdf["cluster_label"].value_counts().to_dict(),
    }

    output_path = args.output or str(RESULTS_DIR / "morans_report.json")
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)
    logger.info(f"Report saved to {output_path}")


if __name__ == "__main__":
    main()
