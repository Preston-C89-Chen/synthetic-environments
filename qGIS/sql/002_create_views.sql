-- Materialized views for QGIS visualization and web map export.
-- Refresh after ingestion/analysis: REFRESH MATERIALIZED VIEW <name>;

-- Parcel + vacancy status (only commercial parcels with vacancy records)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_vacancy AS
SELECT
    p.blklot,
    p.street_name,
    p.zoning_district,
    p.analysis_neighborhood,
    p.supervisor_district,
    p.geometry,
    cv.vacant,
    cv.tax_year,
    cv.rate
FROM parcels p
INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
WHERE p.active = TRUE;

CREATE INDEX IF NOT EXISTS idx_mv_pv_geom ON mv_parcel_vacancy USING GIST (geometry);

-- Parcel + analysis risk scores
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_risk AS
SELECT
    p.blklot,
    p.analysis_neighborhood,
    p.geometry,
    ar.analysis_type,
    ar.score,
    ar.cluster_label,
    ar.p_value,
    ar.run_timestamp
FROM parcels p
JOIN analysis_results ar ON p.blklot = ar.blklot
WHERE p.active = TRUE;

CREATE INDEX IF NOT EXISTS idx_mv_pr_geom ON mv_parcel_risk USING GIST (geometry);

-- Nearest transit stop distance (only commercial parcels, not all 228k)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_transit AS
SELECT
    p.blklot,
    p.geometry,
    p.analysis_neighborhood,
    ts.stop_id   AS nearest_stop_id,
    ts.stop_name AS nearest_stop_name,
    ST_Distance(
        ST_Transform(ST_Centroid(p.geometry), 2227),
        ST_Transform(ts.geometry, 2227)
    ) * 0.3048 AS distance_m
FROM parcels p
INNER JOIN commercial_vacancies cv ON p.blklot = cv.parcelnumber
CROSS JOIN LATERAL (
    SELECT stop_id, stop_name, geometry
    FROM transit_stops
    ORDER BY p.geometry <-> transit_stops.geometry
    LIMIT 1
) ts
WHERE p.active = TRUE;

CREATE INDEX IF NOT EXISTS idx_mv_pt_geom ON mv_parcel_transit USING GIST (geometry);
