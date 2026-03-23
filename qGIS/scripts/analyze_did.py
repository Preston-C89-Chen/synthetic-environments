"""
Run Difference-in-Differences (DiD) regression to estimate the causal
impact of transit service cuts on commercial vacancy rates.

Treatment group: parcels within --treatment-radius of affected transit stops.
Control group: similar parcels near unaffected stops.
Pre/post split defined by --cutoff-date.

Usage:
    python analyze_did.py --cutoff-date 2024-01-01
    python analyze_did.py --treatment-stops 15551,15552 --cutoff-date 2024-06-01
    python analyze_did.py --treatment-radius 400 --cutoff-date 2024-01-01
"""

import argparse
import json
import logging
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from config import RESULTS_DIR, SF_PROJECTED_SRID
from db import get_engine, execute_sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def build_did_panel(engine, treatment_stop_ids: list,
                    treatment_radius_m: float,
                    cutoff_date: str) -> pd.DataFrame:
    """
    Construct a panel dataset for DiD regression.

    Logic:
    1. Buffer treatment stops by treatment_radius_m.
    2. Tag parcels inside buffer as treatment=1, outside as treatment=0.
    3. Aggregate vacancy by parcel for pre-period and post-period.
    4. Return DataFrame with: blklot, treatment, post, vacancy_rate.

    Args:
        engine: SQLAlchemy engine.
        treatment_stop_ids: List of stop_ids affected by service cuts.
                           If empty, uses all stops (and splits by district).
        treatment_radius_m: Buffer radius in meters around treatment stops.
        cutoff_date: Date string (YYYY-MM-DD) dividing pre/post periods.

    Returns:
        Panel DataFrame ready for regression.
    """
    cutoff_year = cutoff_date[:4]
    radius_ft = treatment_radius_m / 0.3048  # SRID 2227 uses feet

    if treatment_stop_ids:
        stop_list = ",".join(f"'{s}'" for s in treatment_stop_ids)
        treatment_condition = f"ts.stop_id IN ({stop_list})"
    else:
        # Default: use supervisor district heuristic — districts with
        # highest transit dependency as treatment
        logger.warning("No treatment stops specified. Using district-based proxy.")
        treatment_condition = "ts.supervisor_district IN ('6', '9', '10', '11')"

    query = f"""
    WITH treatment_parcels AS (
        SELECT DISTINCT p.blklot
        FROM parcels p
        JOIN transit_stops ts
          ON ST_DWithin(
              ST_Transform(ST_Centroid(p.geometry), 2227),
              ST_Transform(ts.geometry, 2227),
              {radius_ft}
          )
        WHERE {treatment_condition}
          AND p.active = TRUE
    ),
    panel AS (
        SELECT
            p.blklot,
            CASE WHEN tp.blklot IS NOT NULL THEN 1 ELSE 0 END AS treatment,
            CASE
                WHEN cv.tax_year IS NOT NULL AND cv.tax_year <> '' AND cv.tax_year >= '{cutoff_year}' THEN 1
                ELSE 0
            END AS post,
            CASE WHEN UPPER(cv.vacant) = 'YES' THEN 1.0 ELSE 0.0 END AS vacant_binary
        FROM parcels p
        INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
        LEFT JOIN treatment_parcels tp ON p.blklot = tp.blklot
        WHERE p.active = TRUE
    )
    SELECT
        blklot,
        treatment,
        post,
        AVG(vacant_binary) AS vacancy_rate,
        COUNT(*) AS n_records
    FROM panel
    GROUP BY blklot, treatment, post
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
    Run DiD OLS regression: vacancy_rate ~ treatment * post.

    The coefficient on treatment:post is the DiD estimator — the causal
    effect of transit service loss on vacancy rates.

    Args:
        panel: DataFrame with treatment, post, vacancy_rate columns.

    Returns:
        Dict with coefficients, p-values, DiD estimate, R-squared, summary.
    """
    if panel.empty:
        logger.error("Empty panel — cannot run regression")
        return {}

    logger.info("Running DiD regression: vacancy_rate ~ treatment * post")
    model = smf.ols("vacancy_rate ~ treatment * post", data=panel)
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
    treatment_parcels = panel[panel["treatment"] == 1]["blklot"].unique()

    def _safe_float(val):
        """Convert to float, replacing NaN/inf with None for JSONB compat."""
        if val is None:
            return None
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return f

    records = []
    for blklot in treatment_parcels:
        r_sq = _safe_float(did_result.get("r_squared"))
        records.append({
            "blklot": blklot,
            "analysis_type": "did",
            "score": _safe_float(did_result.get("did_estimate")),
            "cluster_label": "treatment",
            "p_value": _safe_float(did_result.get("did_pvalue")),
            "metadata": json.dumps({"r_squared": r_sq}),
        })

    df = pd.DataFrame(records)
    df.to_sql("analysis_results", engine, if_exists="append", index=False)
    logger.info(f"Wrote {len(df)} DiD results to analysis_results table")


def main():
    parser = argparse.ArgumentParser(
        description="Run Difference-in-Differences regression on transit impacts"
    )
    parser.add_argument("--treatment-stops", type=str, default=None,
                        help="Comma-separated stop_ids affected by service cuts")
    parser.add_argument("--treatment-radius", type=float, default=400.0,
                        help="Buffer radius in meters around treatment stops")
    parser.add_argument("--cutoff-date", type=str, required=True,
                        help="Date of transit service change (YYYY-MM-DD)")
    parser.add_argument("--output", default=None,
                        help="Path for JSON report (default: results/did_report.json)")
    args = parser.parse_args()

    stop_ids = args.treatment_stops.split(",") if args.treatment_stops else []

    engine = get_engine()
    panel = build_did_panel(engine, stop_ids, args.treatment_radius, args.cutoff_date)

    if panel.empty:
        logger.error("No panel data. Run ingestion first.")
        sys.exit(1)

    result = run_did_regression(panel)
    write_results_to_db(panel, result)

    # Save report
    report = {
        "did_regression": {k: v for k, v in result.items() if k != "summary"},
        "parameters": {
            "treatment_stops": stop_ids,
            "treatment_radius_m": args.treatment_radius,
            "cutoff_date": args.cutoff_date,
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
