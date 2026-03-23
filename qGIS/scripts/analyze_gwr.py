"""
Run Geographically Weighted Regression (GWR) to produce per-parcel
probability scores of vacancy: P(vacant=1).

Independent variables:
    X1: Distance to nearest transit stop (meters)
    X2: Distance to nearest AI hub centroid (SoMa/Mission Bay proxy)
    X3: Historical vacancy turnover rate for the parcel's neighborhood

Writes probability scores back to the analysis_results table.

Usage:
    python analyze_gwr.py
    python analyze_gwr.py --bandwidth adaptive --kernel bisquare
"""

import argparse
import json
import logging
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from mgwr.gwr import GWR
from mgwr.sel_bw import Sel_BW

from config import RESULTS_DIR, SF_PROJECTED_SRID
from db import get_engine, postgis_to_gdf, execute_sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Approximate AI hub centroid (SoMa / Mission Bay area)
AI_HUB_LAT = 37.7750
AI_HUB_LON = -122.3950

FEATURE_QUERY = """
WITH vacancy_data AS (
    SELECT
        p.blklot,
        ST_Centroid(p.geometry) AS geometry,
        p.analysis_neighborhood,
        CASE WHEN UPPER(cv.vacant) = 'YES' THEN 1 ELSE 0 END AS vacant_binary
    FROM parcels p
    INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
    WHERE p.active = TRUE
      AND p.geometry IS NOT NULL
),
neighborhood_turnover AS (
    SELECT
        p.analysis_neighborhood,
        AVG(CASE WHEN UPPER(cv.vacant) = 'YES' THEN 1.0 ELSE 0.0 END) AS historical_turnover
    FROM parcels p
    INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
    WHERE p.active = TRUE
    GROUP BY p.analysis_neighborhood
)
SELECT
    vd.blklot,
    vd.geometry,
    vd.vacant_binary,
    vd.analysis_neighborhood,
    nt.historical_turnover
FROM vacancy_data vd
LEFT JOIN neighborhood_turnover nt
  ON vd.analysis_neighborhood = nt.analysis_neighborhood
"""


def build_feature_matrix() -> gpd.GeoDataFrame:
    """
    Construct the feature matrix for GWR from PostGIS.

    Computes:
    - dist_transit: distance to nearest transit stop (meters)
    - dist_ai_hub: distance to AI hub centroid (meters)
    - historical_turnover: neighborhood-level historical vacancy rate

    Returns:
        GeoDataFrame projected to SF_PROJECTED_SRID with feature columns.
    """
    logger.info("Building feature matrix from PostGIS...")
    gdf = postgis_to_gdf(FEATURE_QUERY)
    logger.info(f"  {len(gdf)} parcel records loaded")

    # Project for distance calculations
    gdf_proj = gdf.to_crs(epsg=SF_PROJECTED_SRID)

    # Compute distance to AI hub
    from shapely.geometry import Point
    ai_hub = gpd.GeoDataFrame(
        geometry=[Point(AI_HUB_LON, AI_HUB_LAT)],
        crs="EPSG:4326"
    ).to_crs(epsg=SF_PROJECTED_SRID)
    ai_hub_point = ai_hub.geometry.iloc[0]

    gdf_proj["dist_ai_hub"] = gdf_proj.geometry.distance(ai_hub_point) * 0.3048  # ft to m
    logger.info(f"  AI hub distance range: {gdf_proj['dist_ai_hub'].min():.0f}m - "
                f"{gdf_proj['dist_ai_hub'].max():.0f}m")

    # Compute distance to nearest transit stop
    logger.info("  Computing nearest transit stop distances...")
    transit_query = "SELECT stop_id, geometry FROM transit_stops"
    stops = postgis_to_gdf(transit_query).to_crs(epsg=SF_PROJECTED_SRID)

    if stops.empty:
        logger.error("No transit stops found. Run ingest_transit_stops.py first.")
        sys.exit(1)

    from shapely.ops import nearest_points
    stop_union = stops.geometry.unary_union

    dist_transit = []
    for geom in gdf_proj.geometry:
        _, nearest = nearest_points(geom, stop_union)
        dist_transit.append(geom.distance(nearest) * 0.3048)  # ft to m

    gdf_proj["dist_transit"] = dist_transit
    logger.info(f"  Transit distance range: {gdf_proj['dist_transit'].min():.0f}m - "
                f"{gdf_proj['dist_transit'].max():.0f}m")

    # Fill missing turnover with citywide average
    mean_turnover = gdf_proj["historical_turnover"].mean()
    gdf_proj["historical_turnover"] = gdf_proj["historical_turnover"].fillna(mean_turnover)

    # Drop rows with any NaN in features
    feature_cols = ["vacant_binary", "dist_transit", "dist_ai_hub", "historical_turnover"]
    before = len(gdf_proj)
    gdf_proj = gdf_proj.dropna(subset=feature_cols)
    logger.info(f"  {before - len(gdf_proj)} rows dropped due to missing features")
    logger.info(f"  Final feature matrix: {len(gdf_proj)} rows")

    return gdf_proj


def fit_gwr(gdf: gpd.GeoDataFrame, kernel: str = "bisquare") -> dict:
    """
    Fit GWR model with automatic bandwidth selection.

    Args:
        gdf: Projected GeoDataFrame with feature columns.
        kernel: Kernel function ('gaussian', 'bisquare', 'exponential').

    Returns:
        Dict with bandwidth, AICc, R2, and per-observation predictions.
    """
    coords = np.column_stack((gdf.geometry.x, gdf.geometry.y))
    y = gdf["vacant_binary"].values.reshape(-1, 1)
    X = gdf[["dist_transit", "dist_ai_hub", "historical_turnover"]].values

    # Standardize features for numerical stability
    X_mean = X.mean(axis=0)
    X_std = X.std(axis=0)
    X_std[X_std == 0] = 1
    X_scaled = (X - X_mean) / X_std

    logger.info(f"Selecting optimal bandwidth (kernel={kernel})...")
    selector = Sel_BW(coords, y, X_scaled, kernel=kernel)
    bw = selector.search()
    logger.info(f"  Optimal bandwidth: {bw}")

    logger.info("Fitting GWR model...")
    model = GWR(coords, y, X_scaled, bw=bw, kernel=kernel)
    results = model.fit()

    # Clip predictions to [0, 1] range for interpretability
    predictions = np.clip(results.predy.flatten(), 0, 1)

    output = {
        "bandwidth": float(bw),
        "aicc": float(results.aicc),
        "r_squared": float(results.R2),
        "predictions": predictions.tolist(),
        "local_r2": results.localR2.flatten().tolist(),
        "feature_names": ["dist_transit", "dist_ai_hub", "historical_turnover"],
        "feature_means": X_mean.tolist(),
        "feature_stds": X_std.tolist(),
    }

    logger.info(f"  AICc: {output['aicc']:.2f}")
    logger.info(f"  R-squared: {output['r_squared']:.4f}")
    logger.info(f"  Prediction range: [{min(predictions):.3f}, {max(predictions):.3f}]")

    return output


def write_risk_scores(gdf: gpd.GeoDataFrame, predictions: list):
    """Write per-parcel P(vacancy) scores to analysis_results table."""
    execute_sql("DELETE FROM analysis_results WHERE analysis_type = 'gwr'")

    engine = get_engine()
    records = []
    for i, (_, row) in enumerate(gdf.iterrows()):
        records.append({
            "blklot": row["blklot"],
            "analysis_type": "gwr",
            "score": float(predictions[i]),
            "cluster_label": (
                "high_risk" if predictions[i] > 0.7
                else "medium_risk" if predictions[i] > 0.3
                else "low_risk"
            ),
            "p_value": None,
        })

    df = pd.DataFrame(records)
    df.to_sql("analysis_results", engine, if_exists="append", index=False)
    logger.info(f"Wrote {len(df)} GWR risk scores to analysis_results table")


def main():
    parser = argparse.ArgumentParser(
        description="Run GWR to predict per-parcel vacancy probability"
    )
    parser.add_argument("--kernel", choices=["gaussian", "bisquare", "exponential"],
                        default="bisquare", help="Kernel function")
    parser.add_argument("--output", default=None,
                        help="Path for JSON report (default: results/gwr_report.json)")
    args = parser.parse_args()

    gdf = build_feature_matrix()
    if gdf.empty:
        logger.error("No feature data. Run ingestion first.")
        sys.exit(1)

    result = fit_gwr(gdf, kernel=args.kernel)
    write_risk_scores(gdf, result["predictions"])

    # Neighborhood summary
    gdf["risk_score"] = result["predictions"]
    neighborhood_risk = (
        gdf.groupby("analysis_neighborhood")["risk_score"]
        .agg(["mean", "std", "count"])
        .sort_values("mean", ascending=False)
    )

    report = {
        "gwr_model": {k: v for k, v in result.items()
                      if k not in ("predictions", "local_r2")},
        "parameters": {"kernel": args.kernel},
        "risk_summary": {
            "high_risk_parcels": int(sum(1 for p in result["predictions"] if p > 0.7)),
            "medium_risk_parcels": int(sum(1 for p in result["predictions"] if 0.3 < p <= 0.7)),
            "low_risk_parcels": int(sum(1 for p in result["predictions"] if p <= 0.3)),
        },
        "neighborhood_risk": neighborhood_risk.head(15).to_dict(orient="index"),
    }

    output_path = args.output or str(RESULTS_DIR / "gwr_report.json")
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    logger.info(f"Report saved to {output_path}")


if __name__ == "__main__":
    main()
