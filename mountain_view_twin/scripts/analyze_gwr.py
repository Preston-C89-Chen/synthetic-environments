"""
Run Geographically Weighted Regression (GWR) to produce per-parcel
development intensity scores.

Independent variables:
    X1: Distance to nearest VTA transit stop (meters)
    X2: Distance to Googleplex tech hub centroid (meters)
    X3: Neighborhood-level land use mix index (Shannon entropy)

Dependent variable: normalized log(total_value) as development intensity proxy.

Writes scores back to the analysis_results table.

Usage:
    python analyze_gwr.py
    python analyze_gwr.py --kernel bisquare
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

from config import RESULTS_DIR, PROJECTED_SRID, TECH_HUB_LAT, TECH_HUB_LON
from db import get_engine, postgis_to_gdf, execute_sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

FEATURE_QUERY = """
SELECT
    p.apn,
    ST_Centroid(p.geometry) AS geometry,
    COUNT(b.id) AS building_count,
    COALESCE(SUM(ST_Area(ST_Transform(b.geometry, 2227))), 0) AS total_footprint_sqft,
    ST_Area(ST_Transform(p.geometry, 2227)) AS parcel_area_sqft,
    z.zone_code
FROM parcels p
LEFT JOIN buildings b ON ST_Intersects(p.geometry, b.geometry)
LEFT JOIN zoning_districts z ON ST_Within(ST_Centroid(p.geometry), z.geometry)
WHERE p.geometry IS NOT NULL
GROUP BY p.apn, p.geometry, z.zone_code
HAVING ST_Area(ST_Transform(p.geometry, 2227)) > 0
"""


def compute_zoning_mix(gdf: gpd.GeoDataFrame) -> pd.Series:
    """
    Compute Shannon entropy of zoning codes as a proxy for land use mix.

    Uses global distribution — assigns the same mix index to all parcels.
    """
    if "zone_code" not in gdf.columns or gdf["zone_code"].isna().all():
        logger.warning("No zone_code data available; using uniform mix index")
        return pd.Series(0.5, index=gdf.index)

    use_counts = gdf["zone_code"].value_counts(normalize=True)
    global_entropy = -np.sum(use_counts * np.log(use_counts + 1e-10))
    max_entropy = np.log(len(use_counts)) if len(use_counts) > 1 else 1.0

    normalized = global_entropy / max_entropy if max_entropy > 0 else 0.5
    return pd.Series(normalized, index=gdf.index)


def build_feature_matrix() -> gpd.GeoDataFrame:
    """
    Construct the feature matrix for GWR from PostGIS.

    Computes:
    - dist_transit: distance to nearest transit stop (meters)
    - dist_tech_hub: distance to Googleplex centroid (meters)
    - land_use_mix: Shannon entropy of land use mix
    """
    logger.info("Building feature matrix from PostGIS...")
    gdf = postgis_to_gdf(FEATURE_QUERY)
    logger.info(f"  {len(gdf)} parcel records loaded")

    gdf["building_count"] = gdf["building_count"].astype(float)
    gdf["total_footprint_sqft"] = gdf["total_footprint_sqft"].astype(float)
    gdf["parcel_area_sqft"] = gdf["parcel_area_sqft"].astype(float)

    gdf_proj = gdf.to_crs(epsg=PROJECTED_SRID)

    # Distance to Googleplex
    from shapely.geometry import Point
    tech_hub = gpd.GeoDataFrame(
        geometry=[Point(TECH_HUB_LON, TECH_HUB_LAT)],
        crs="EPSG:4326"
    ).to_crs(epsg=PROJECTED_SRID)
    tech_hub_point = tech_hub.geometry.iloc[0]

    gdf_proj["dist_tech_hub"] = gdf_proj.geometry.distance(tech_hub_point) * 0.3048
    logger.info(f"  Tech hub distance range: {gdf_proj['dist_tech_hub'].min():.0f}m - "
                f"{gdf_proj['dist_tech_hub'].max():.0f}m")

    # Distance to nearest transit stop
    logger.info("  Computing nearest transit stop distances...")
    transit_query = "SELECT stop_id, geometry FROM transit_stops"
    try:
        stops = postgis_to_gdf(transit_query).to_crs(epsg=PROJECTED_SRID)
    except Exception:
        logger.warning("No transit stops table found; using placeholder distances")
        stops = gpd.GeoDataFrame()

    if stops.empty:
        gdf_proj["dist_transit"] = 1000.0
    else:
        from shapely.ops import nearest_points
        stop_union = stops.geometry.unary_union

        dist_transit = []
        for geom in gdf_proj.geometry:
            _, nearest = nearest_points(geom, stop_union)
            dist_transit.append(geom.distance(nearest) * 0.3048)

        gdf_proj["dist_transit"] = dist_transit
        logger.info(f"  Transit distance range: {gdf_proj['dist_transit'].min():.0f}m - "
                    f"{gdf_proj['dist_transit'].max():.0f}m")

    # Zoning mix
    gdf_proj["zoning_mix"] = compute_zoning_mix(gdf_proj)

    # Dependent variable: building coverage ratio (footprint / parcel area)
    gdf_proj["coverage_ratio"] = gdf_proj["total_footprint_sqft"] / gdf_proj["parcel_area_sqft"]
    gdf_proj["coverage_ratio"] = gdf_proj["coverage_ratio"].clip(0, 1)

    feature_cols = ["coverage_ratio", "dist_transit", "dist_tech_hub", "zoning_mix"]
    before = len(gdf_proj)
    gdf_proj = gdf_proj.dropna(subset=feature_cols)
    logger.info(f"  {before - len(gdf_proj)} rows dropped due to missing features")
    logger.info(f"  Final feature matrix: {len(gdf_proj)} rows")

    return gdf_proj


def fit_gwr(gdf: gpd.GeoDataFrame, kernel: str = "bisquare") -> dict:
    """
    Fit GWR model with automatic bandwidth selection.
    """
    coords = np.column_stack((gdf.geometry.x, gdf.geometry.y))
    y = gdf["coverage_ratio"].values.reshape(-1, 1)
    X = gdf[["dist_transit", "dist_tech_hub", "zoning_mix"]].values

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

    predictions = np.clip(results.predy.flatten(), 0, 1)

    output = {
        "bandwidth": float(bw),
        "aicc": float(results.aicc),
        "r_squared": float(results.R2),
        "predictions": predictions.tolist(),
        "local_r2": results.localR2.flatten().tolist(),
        "feature_names": ["dist_transit", "dist_tech_hub", "zoning_mix"],
        "feature_means": X_mean.tolist(),
        "feature_stds": X_std.tolist(),
    }

    logger.info(f"  AICc: {output['aicc']:.2f}")
    logger.info(f"  R-squared: {output['r_squared']:.4f}")
    logger.info(f"  Prediction range: [{min(predictions):.3f}, {max(predictions):.3f}]")

    return output


def write_intensity_scores(gdf: gpd.GeoDataFrame, predictions: list):
    """Write per-parcel development intensity scores to analysis_results."""
    execute_sql("DELETE FROM analysis_results WHERE analysis_type = 'gwr'")

    engine = get_engine()
    records = []
    for i, (_, row) in enumerate(gdf.iterrows()):
        records.append({
            "apn": row["apn"],
            "analysis_type": "gwr",
            "score": float(predictions[i]),
            "cluster_label": (
                "high_intensity" if predictions[i] > 0.7
                else "medium_intensity" if predictions[i] > 0.3
                else "low_intensity"
            ),
            "p_value": None,
        })

    df = pd.DataFrame(records)
    df.to_sql("analysis_results", engine, if_exists="append", index=False)
    logger.info(f"Wrote {len(df)} GWR scores to analysis_results table")


def main():
    parser = argparse.ArgumentParser(
        description="Run GWR to predict per-parcel development intensity"
    )
    parser.add_argument("--kernel", choices=["gaussian", "bisquare", "exponential"],
                        default="bisquare", help="Kernel function")
    parser.add_argument("--output", default=None,
                        help="Path for JSON report")
    args = parser.parse_args()

    gdf = build_feature_matrix()
    if gdf.empty:
        logger.error("No feature data. Run ingestion first.")
        sys.exit(1)

    result = fit_gwr(gdf, kernel=args.kernel)
    write_intensity_scores(gdf, result["predictions"])

    report = {
        "gwr_model": {k: v for k, v in result.items()
                      if k not in ("predictions", "local_r2")},
        "parameters": {"kernel": args.kernel},
        "intensity_summary": {
            "high_intensity_parcels": int(sum(1 for p in result["predictions"] if p > 0.7)),
            "medium_intensity_parcels": int(sum(1 for p in result["predictions"] if 0.3 < p <= 0.7)),
            "low_intensity_parcels": int(sum(1 for p in result["predictions"] if p <= 0.3)),
        },
    }

    output_path = args.output or str(RESULTS_DIR / "gwr_report.json")
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    logger.info(f"Report saved to {output_path}")


if __name__ == "__main__":
    main()
