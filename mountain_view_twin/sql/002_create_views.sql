-- Materialized views for web map export and analysis queries.
-- Refresh after ingestion/analysis: REFRESH MATERIALIZED VIEW <name>;

-- Parcel + zoning (spatial join: parcel centroid inside zoning polygon)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_zoning AS
SELECT
    p.apn,
    p.site_address,
    p.geometry,
    z.zone_code,
    z.zone_name
FROM parcels p
LEFT JOIN zoning_districts z
  ON ST_Within(ST_Centroid(p.geometry), z.geometry);

CREATE INDEX IF NOT EXISTS idx_mv_pz_geom ON mv_parcel_zoning USING GIST (geometry);

-- Parcel + nearest transit stop distance
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_transit AS
SELECT
    p.apn,
    p.geometry,
    ts.stop_id   AS nearest_stop_id,
    ts.stop_name AS nearest_stop_name,
    ST_Distance(
        ST_Transform(ST_Centroid(p.geometry), 2227),
        ST_Transform(ts.geometry, 2227)
    ) * 0.3048 AS distance_m
FROM parcels p
CROSS JOIN LATERAL (
    SELECT stop_id, stop_name, geometry
    FROM transit_stops
    ORDER BY p.geometry <-> transit_stops.geometry
    LIMIT 1
) ts;

CREATE INDEX IF NOT EXISTS idx_mv_pt_geom ON mv_parcel_transit USING GIST (geometry);

-- Building density per parcel (count + total footprint area)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_building_density AS
SELECT
    p.apn,
    p.geometry,
    COUNT(b.id) AS building_count,
    COALESCE(SUM(ST_Area(ST_Transform(b.geometry, 2227))), 0) AS total_footprint_sqft
FROM parcels p
LEFT JOIN buildings b ON ST_Intersects(p.geometry, b.geometry)
GROUP BY p.apn, p.geometry;

CREATE INDEX IF NOT EXISTS idx_mv_bd_geom ON mv_building_density USING GIST (geometry);

-- Parcel + analysis risk scores
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_parcel_analysis AS
SELECT
    p.apn,
    p.geometry,
    ar.analysis_type,
    ar.score,
    ar.cluster_label,
    ar.p_value,
    ar.run_timestamp
FROM parcels p
JOIN analysis_results ar ON p.apn = ar.apn;

CREATE INDEX IF NOT EXISTS idx_mv_pa_geom ON mv_parcel_analysis USING GIST (geometry);
