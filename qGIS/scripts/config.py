"""
Shared configuration for the SF Predictive Spatial Engine.

Reads database credentials and API tokens from .env file.
All scripts import from here rather than hardcoding values.

Usage:
    from config import DATABASE_URL, DATASET_PARCELS, RESULTS_DIR
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (qGIS/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

# PostGIS connection
PGHOST = os.getenv("PGHOST", "localhost")
PGPORT = os.getenv("PGPORT", "5432")
PGDATABASE = os.getenv("PGDATABASE", "sf_spatial")
PGUSER = os.getenv("PGUSER", "sf_user")
PGPASSWORD = os.getenv("PGPASSWORD", "sf_pass")

DATABASE_URL = f"postgresql://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{PGDATABASE}"

# Socrata API
SOCRATA_DOMAIN = os.getenv("SOCRATA_DOMAIN", "data.sfgov.org")
SOCRATA_APP_TOKEN = os.getenv("SOCRATA_APP_TOKEN", None)

# Dataset identifiers (Socrata 4x4 codes)
DATASET_PARCELS = "acdm-wktn"           # Parcels - Active and Retired (MultiPolygon)
DATASET_VACANCIES = "rzkk-54yv"          # Commercial Vacancy Tax
DATASET_EVICTIONS = "5cei-gny5"          # Eviction Notices
DATASET_TRANSIT_STOPS = "i28k-bkz6"     # SFMTA Transit Stops

# Spatial reference
SRID = 4326
SF_PROJECTED_SRID = 2227                 # CA State Plane Zone III (feet)

# Paths
RESULTS_DIR = _PROJECT_ROOT / "results"
WEBMAP_DATA_DIR = _PROJECT_ROOT / "webmap" / "data"
RESULTS_DIR.mkdir(exist_ok=True)
WEBMAP_DATA_DIR.mkdir(parents=True, exist_ok=True)
