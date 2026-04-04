-- Mountain View Digital Twin — Database Schema
-- Auto-runs on first `docker compose up` via /docker-entrypoint-initdb.d/

CREATE EXTENSION IF NOT EXISTS postgis;

-- ============================================================
-- Table: parcels
-- Source: City of Mountain View ArcGIS Hub
-- Universal join key: apn (Assessor Parcel Number)
-- ============================================================
CREATE TABLE IF NOT EXISTS parcels (
    id                    SERIAL PRIMARY KEY,
    apn                   TEXT NOT NULL,
    site_address          TEXT,
    situs_city            TEXT,
    situs_zip             TEXT,
    tax_rate_area         TEXT,
    geometry              GEOMETRY(Polygon, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_parcels_apn ON parcels (apn);
CREATE INDEX IF NOT EXISTS idx_parcels_geom ON parcels USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_parcels_city ON parcels (situs_city);

-- ============================================================
-- Table: zoning_districts
-- Source: City of Mountain View ArcGIS Hub
-- ============================================================
CREATE TABLE IF NOT EXISTS zoning_districts (
    id                    SERIAL PRIMARY KEY,
    zone_code             TEXT,
    zone_name             TEXT,
    description           TEXT,
    geometry              GEOMETRY(Polygon, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_zoning_geom ON zoning_districts USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_zoning_code ON zoning_districts (zone_code);

-- ============================================================
-- Table: land_use
-- Source: City of Mountain View General Plan
-- ============================================================
CREATE TABLE IF NOT EXISTS land_use (
    id                    SERIAL PRIMARY KEY,
    lu_code               TEXT,
    lu_designation        TEXT,
    description           TEXT,
    geometry              GEOMETRY(Polygon, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_land_use_geom ON land_use USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_land_use_code ON land_use (lu_code);

-- ============================================================
-- Table: buildings
-- Source: OpenStreetMap via Overpass API
-- ============================================================
CREATE TABLE IF NOT EXISTS buildings (
    id                    SERIAL PRIMARY KEY,
    osm_id                BIGINT UNIQUE,
    building_type         TEXT,
    name                  TEXT,
    levels                INTEGER,
    height                DOUBLE PRECISION,
    geometry              GEOMETRY(Polygon, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_buildings_geom ON buildings USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_buildings_osm ON buildings (osm_id);

-- ============================================================
-- Table: transit_stops
-- Source: VTA GTFS feed
-- ============================================================
CREATE TABLE IF NOT EXISTS transit_stops (
    id                    SERIAL PRIMARY KEY,
    stop_id               TEXT UNIQUE,
    stop_name             TEXT,
    stop_code             TEXT,
    latitude              DOUBLE PRECISION,
    longitude             DOUBLE PRECISION,
    location_type         INTEGER DEFAULT 0,
    geometry              GEOMETRY(Point, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stops_geom ON transit_stops USING GIST (geometry);

-- ============================================================
-- Table: roads
-- Source: OpenStreetMap via Overpass API
-- ============================================================
CREATE TABLE IF NOT EXISTS roads (
    id                    SERIAL PRIMARY KEY,
    osm_id                BIGINT UNIQUE,
    road_name             TEXT,
    highway_type          TEXT,
    lanes                 INTEGER,
    surface               TEXT,
    geometry              GEOMETRY(LineString, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_roads_geom ON roads USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_roads_type ON roads (highway_type);

-- ============================================================
-- Table: analysis_results
-- Stores per-parcel inference scores from statistical models.
-- ============================================================
CREATE TABLE IF NOT EXISTS analysis_results (
    id                    SERIAL PRIMARY KEY,
    apn                   TEXT NOT NULL,
    analysis_type         TEXT NOT NULL,
    score                 DOUBLE PRECISION,
    cluster_label         TEXT,
    p_value               DOUBLE PRECISION,
    run_timestamp         TIMESTAMPTZ DEFAULT NOW(),
    metadata              JSONB
);

CREATE INDEX IF NOT EXISTS idx_results_apn ON analysis_results (apn);
CREATE INDEX IF NOT EXISTS idx_results_type ON analysis_results (analysis_type);
