"""
Run Difference-in-Differences (DiD) regression to estimate the causal
impact of proximity to the tech corridor (North Bayshore) on property values.

Treatment group: parcels within --treatment-radius of the Googleplex centroid.
Control group: parcels farther away.
Pre/post split defined by --cutoff-date (e.g., Google campus expansion).

Usage:
    python analyze_did.py --cutoff-date 2020-01-01
    python analyze_did.py --treatment-radius 1000 --cutoff-date 2020-01-01
"""

import argparse
import json
import logging
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from config import RESULTS_DIR, PROJECTED_SRID, TECH_HUB_LAT, TECH_HUB_LON
from db import get_engine, execute_sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def build_did_panel(engine, treatment_radius_m: float,
                    cutoff_date: str) -> pd.DataFrame:
    """
    Construct a panel dataset for DiD regression.

    Treatment: parcels within treatment_radius_m of Googleplex.
    Outcome: log(total_value) as a proxy for development intensity.

    Args:
        engine: SQLAlchemy engine.
        treatment_radius_m: Buffer radius around tech hub.
        cutoff_date: Date string (YYYY-MM-DD) dividing pre/post periods.

    Returns:
        Panel DataFrame ready for regression.
    """
    radius_ft = treatment_radius_m / 0.3048

    query = f"""
    WITH tech_hub AS (
        SELECT ST_Transform(
            ST_SetSRID(ST_MakePoint({TECH_HUB_LON}, {TECH_HUB_LAT}), 4326),
            {PROJECTED_SRID}
        ) AS geom
    ),
    parcel_buildings AS (
        SELECT
            p.apn,
            p.ingested_at,
            COUNT(b.id) AS building_count,
            COALESCE(SUM(ST_Area(ST_Transform(b.geometry, {PROJECTED_SRID}))), 0) AS total_footprint_sqft,
            ST_Area(ST_Transform(p.geometry, {PROJECTED_SRID})) AS parcel_area_sqft,
            ST_Distance(
                ST_Transform(ST_Centroid(p.geometry), {PROJECTED_SRID}),
                th.geom
            ) AS dist_ft
        FROM parcels p
        CROSS JOIN tech_hub th
        LEFT JOIN buildings b ON ST_Intersects(p.geometry, b.geometry)
        WHERE p.geometry IS NOT NULL
        GROUP BY p.apn, p.ingested_at, p.geometry, th.geom
    )
    SELECT
        apn,
        CASE WHEN dist_ft <= {radius_ft} THEN 1 ELSE 0 END AS treatment,
        CASE WHEN ingested_at >= '{cutoff_date}' THEN 1 ELSE 0 END AS post,
        CASE WHEN parcel_area_sqft > 0
             THEN total_footprint_sqft / parcel_area_sqft
             ELSE 0 END AS coverage_ratio,
        building_count
    FROM parcel_buildings
    WHERE parcel_area_sqft > 0
    """

    logger.info("Building DiD panel from PostGIS...")
    df = pd.read_sql(query, engine)
    logger.info(f"  Panel: {len(df)} rows")
    logger.info(f"  Treatment: {(df['treatment'] == 1).sum()} obs, "
                f"Control: {(df['treatment'] == 0).sum()} obs")
    logger.info(f"  Pre: {(df['post'] == 0).sum()} obs, "
                f"Post: {(df['post'] == 1).sum()} obs")

    return df


def run_did_regression(panel: pd.DataFrame) -> dict:
    """
    Run DiD OLS regression: coverage_ratio ~ treatment * post.

    The coefficient on treatment:post is the DiD estimator.
    """
    if panel.empty:
        logger.error("Empty panel — cannot run regression")
        return {}

    logger.info("Running DiD regression: coverage_ratio ~ treatment * post")
    model = smf.ols("coverage_ratio ~ treatment * post", data=panel)
    results = model.fit()

    did_key = "treatment:post"
    output = {
        "did_estimate": float(results.params.get(did_key, np.nan)),
        "did_pvalue": float(results.pvalues.get(did_key, np.nan)),
        "did_stderr": float(results.bse.get(did_key, np.nan)),
        "coefficients": {k: float(v) for k, v in results.params.items()},
        "p_values": {k: float(v) for k, v in results.pvalues.items()},
        "r_squared": float(results.rsquared),
        "n_observations": int(results.nobs),
        "summary": str(results.summary()),
    }

    logger.info(f"  DiD estimate: {output['did_estimate']:.4f} "
                f"(p={output['did_pvalue']:.4f})")
    logger.info(f"  R-squared: {output['r_squared']:.4f}")

    return output


def write_results_to_db(panel: pd.DataFrame, did_result: dict):
    """Write DiD treatment effect to analysis_results table."""
    execute_sql("DELETE FROM analysis_results WHERE analysis_type = 'did'")

    engine = get_engine()
    treatment_parcels = panel[panel["treatment"] == 1]["apn"].unique()

    def _safe_float(val):
        if val is None:
            return None
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return f

    records = []
    for apn in treatment_parcels:
        records.append({
            "apn": apn,
            "analysis_type": "did",
            "score": _safe_float(did_result.get("did_estimate")),
            "cluster_label": "treatment",
            "p_value": _safe_float(did_result.get("did_pvalue")),
            "metadata": json.dumps({
                "r_squared": _safe_float(did_result.get("r_squared"))
            }),
        })

    df = pd.DataFrame(records)
    df.to_sql("analysis_results", engine, if_exists="append", index=False)
    logger.info(f"Wrote {len(df)} DiD results to analysis_results table")


def main():
    parser = argparse.ArgumentParser(
        description="Run DiD regression on tech corridor impact"
    )
    parser.add_argument("--treatment-radius", type=float, default=1500.0,
                        help="Buffer radius in meters around Googleplex (default: 1500)")
    parser.add_argument("--cutoff-date", type=str, default="2020-01-01",
                        help="Pre/post cutoff date (YYYY-MM-DD)")
    parser.add_argument("--output", default=None,
                        help="Path for JSON report")
    args = parser.parse_args()

    engine = get_engine()
    panel = build_did_panel(engine, args.treatment_radius, args.cutoff_date)

    if panel.empty:
        logger.error("No panel data. Run ingestion first.")
        sys.exit(1)

    result = run_did_regression(panel)
    write_results_to_db(panel, result)

    report = {
        "did_regression": {k: v for k, v in result.items() if k != "summary"},
        "parameters": {
            "treatment_radius_m": args.treatment_radius,
            "cutoff_date": args.cutoff_date,
            "tech_hub": f"({TECH_HUB_LAT}, {TECH_HUB_LON})",
        },
        "panel_stats": {
            "total_rows": len(panel),
            "treatment_obs": int((panel["treatment"] == 1).sum()),
            "control_obs": int((panel["treatment"] == 0).sum()),
        },
        "summary_text": result.get("summary", ""),
    }

    output_path = args.output or str(RESULTS_DIR / "did_report.json")
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)
    logger.info(f"Report saved to {output_path}")


if __name__ == "__main__":
    main()
