"""
Database connection utilities for PostGIS.

Provides a SQLAlchemy engine factory and convenience functions
for reading/writing GeoDataFrames to PostGIS.

Usage:
    from db import get_engine, gdf_to_postgis, postgis_to_gdf
"""

from sqlalchemy import create_engine, text
import geopandas as gpd

from config import DATABASE_URL


_engine = None


def get_engine():
    """Create or return the cached SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_engine(DATABASE_URL, echo=False)
    return _engine


def gdf_to_postgis(gdf: gpd.GeoDataFrame, table_name: str,
                    if_exists: str = "replace") -> int:
    """
    Write a GeoDataFrame to PostGIS.

    When if_exists='replace', uses TRUNCATE instead of DROP to avoid
    breaking materialized views that depend on the table.

    Args:
        gdf: GeoDataFrame with geometry column.
        table_name: Target table name.
        if_exists: 'replace', 'append', or 'fail'.

    Returns:
        Number of rows written.
    """
    engine = get_engine()
    if if_exists == "replace":
        with engine.connect() as conn:
            # Check if table exists before truncating
            exists = conn.execute(text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                "WHERE table_name = :t)"
            ), {"t": table_name}).scalar()
            if exists:
                conn.execute(text(f"TRUNCATE TABLE {table_name} RESTART IDENTITY"))
                conn.commit()
        gdf.to_postgis(table_name, engine, if_exists="append", index=False)
    else:
        gdf.to_postgis(table_name, engine, if_exists=if_exists, index=False)
    return len(gdf)


def postgis_to_gdf(query: str, geom_col: str = "geometry") -> gpd.GeoDataFrame:
    """
    Read a SQL query result into a GeoDataFrame.

    Args:
        query: SQL query (must include a geometry column).
        geom_col: Name of the geometry column.

    Returns:
        GeoDataFrame.
    """
    engine = get_engine()
    return gpd.read_postgis(query, engine, geom_col=geom_col)


def execute_sql(sql: str):
    """Execute raw SQL against the database."""
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text(sql))
        conn.commit()
