"""
Shared configuration for the Mountain View Digital Twin.

Reads database credentials from .env file.
All scripts import from here rather than hardcoding values.

Usage:
    from config import DATABASE_URL, MV_BBOX, RESULTS_DIR
"""

import os
from pathlib import Path

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

# PostGIS connection
PGHOST = os.getenv("PGHOST", "localhost")
PGPORT = os.getenv("PGPORT", "5433")
PGDATABASE = os.getenv("PGDATABASE", "mv_spatial")
PGUSER = os.getenv("PGUSER", "mv_user")
PGPASSWORD = os.getenv("PGPASSWORD", "mv_pass")

DATABASE_URL = f"postgresql://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{PGDATABASE}"

# Spatial reference
SRID = 4326
PROJECTED_SRID = 2227  # CA State Plane Zone III (feet)

# Mountain View bounding box (south, west, north, east)
MV_BBOX = (37.36, -122.12, 37.45, -122.05)

# Tech hub centroid (Googleplex)
TECH_HUB_LAT = 37.4220
TECH_HUB_LON = -122.0841

# ArcGIS endpoints (City of Mountain View GIS)
ARCGIS_PARCELS_URL = (
    "https://maps.mountainview.gov/arcgis/rest/services"
    "/Public/Parcel/MapServer/0/query"
)
ARCGIS_ZONING_URL = (
    "https://maps.mountainview.gov/arcgis/rest/services"
    "/Public/ZoningDistrict/MapServer/0/query"
)
ARCGIS_LAND_USE_URL = (
    "https://maps.mountainview.gov/arcgis/rest/services"
    "/Public/GPLU/MapServer/0/query"
)
ARCGIS_BUILDINGS_URL = (
    "https://services1.arcgis.com/Ps0xUhK5N3PQT26Q/arcgis/rest/services"
    "/BuildingFootprintMV/FeatureServer/0/query"
)

# VTA GTFS feed
VTA_GTFS_URL = "https://gtfs.vta.org/gtfs_vta.zip"

# OpenStreetMap Overpass API
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"

# Paths
RESULTS_DIR = _PROJECT_ROOT / "results"
WEBMAP_DATA_DIR = _PROJECT_ROOT / "webmap" / "data"
RESULTS_DIR.mkdir(exist_ok=True)
WEBMAP_DATA_DIR.mkdir(parents=True, exist_ok=True)
