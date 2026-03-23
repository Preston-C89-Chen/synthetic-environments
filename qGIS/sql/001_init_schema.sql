-- SF Predictive Spatial Engine — Database Schema
-- Auto-runs on first `docker compose up` via /docker-entrypoint-initdb.d/

CREATE EXTENSION IF NOT EXISTS postgis;

-- ============================================================
-- Table: parcels
-- Source: DataSF acdm-wktn (Parcels - Active and Retired)
-- Universal join key: blklot (block + lot concatenated)
-- ============================================================
CREATE TABLE IF NOT EXISTS parcels (
    id                    SERIAL PRIMARY KEY,
    mapblklot             TEXT,
    blklot                TEXT NOT NULL,
    block_num             TEXT,
    lot_num               TEXT,
    from_address          TEXT,
    to_address            TEXT,
    street_name           TEXT,
    street_type           TEXT,
    zoning_code           TEXT,
    zoning_district       TEXT,
    active                BOOLEAN DEFAULT TRUE,
    supervisor_district   TEXT,
    analysis_neighborhood TEXT,
    geometry              GEOMETRY(MultiPolygon, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_parcels_blklot ON parcels (blklot);
CREATE INDEX IF NOT EXISTS idx_parcels_geom ON parcels USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_parcels_neighborhood ON parcels (analysis_neighborhood);

-- ============================================================
-- Table: commercial_vacancies
-- Source: DataSF rzkk-54yv (Commercial Vacancy Tax)
-- ============================================================
CREATE TABLE IF NOT EXISTS commercial_vacancies (
    id                    SERIAL PRIMARY KEY,
    parcelnumber          TEXT NOT NULL,
    block                 TEXT,
    lot                   TEXT,
    address               TEXT,
    tax_year              TEXT,
    filed                 TEXT,
    vacant                TEXT,
    rate                  NUMERIC,
    filer_type            TEXT,
    entity                TEXT,
    analysis_neighborhood TEXT,
    supervisor_district   TEXT,
    latitude              DOUBLE PRECISION,
    longitude             DOUBLE PRECISION,
    geometry              GEOMETRY(Point, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vacancies_parcel ON commercial_vacancies (parcelnumber);
CREATE INDEX IF NOT EXISTS idx_vacancies_geom ON commercial_vacancies USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_vacancies_vacant ON commercial_vacancies (vacant);
CREATE INDEX IF NOT EXISTS idx_vacancies_year ON commercial_vacancies (tax_year);

-- ============================================================
-- Table: eviction_notices
-- Source: DataSF 5cei-gny5
-- ============================================================
CREATE TABLE IF NOT EXISTS eviction_notices (
    id                     SERIAL PRIMARY KEY,
    eviction_id            TEXT UNIQUE,
    address                TEXT,
    city                   TEXT,
    state                  TEXT,
    zip                    TEXT,
    file_date              DATE,
    non_payment            BOOLEAN DEFAULT FALSE,
    breach                 BOOLEAN DEFAULT FALSE,
    nuisance               BOOLEAN DEFAULT FALSE,
    illegal_use            BOOLEAN DEFAULT FALSE,
    owner_move_in          BOOLEAN DEFAULT FALSE,
    demolition             BOOLEAN DEFAULT FALSE,
    ellis_act_withdrawal   BOOLEAN DEFAULT FALSE,
    capital_improvement    BOOLEAN DEFAULT FALSE,
    development            BOOLEAN DEFAULT FALSE,
    other_cause            BOOLEAN DEFAULT FALSE,
    supervisor_district    INTEGER,
    neighborhood           TEXT,
    geometry               GEOMETRY(Point, 4326),
    ingested_at            TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_evictions_geom ON eviction_notices USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_evictions_date ON eviction_notices (file_date);
CREATE INDEX IF NOT EXISTS idx_evictions_neighborhood ON eviction_notices (neighborhood);

-- ============================================================
-- Table: transit_stops
-- Source: DataSF i28k-bkz6 (SFMTA Transit Stops)
-- ============================================================
CREATE TABLE IF NOT EXISTS transit_stops (
    id                    SERIAL PRIMARY KEY,
    stop_id               TEXT UNIQUE,
    stop_name             TEXT,
    shelter               TEXT,
    supervisor_district   TEXT,
    latitude              DOUBLE PRECISION,
    longitude             DOUBLE PRECISION,
    geometry              GEOMETRY(Point, 4326),
    ingested_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stops_geom ON transit_stops USING GIST (geometry);

-- ============================================================
-- Table: analysis_results
-- Stores per-parcel inference scores from statistical models.
-- ============================================================
CREATE TABLE IF NOT EXISTS analysis_results (
    id                    SERIAL PRIMARY KEY,
    blklot                TEXT NOT NULL,
    analysis_type         TEXT NOT NULL,
    score                 DOUBLE PRECISION,
    cluster_label         TEXT,
    p_value               DOUBLE PRECISION,
    run_timestamp         TIMESTAMPTZ DEFAULT NOW(),
    metadata              JSONB
);

CREATE INDEX IF NOT EXISTS idx_results_blklot ON analysis_results (blklot);
CREATE INDEX IF NOT EXISTS idx_results_type ON analysis_results (analysis_type);
