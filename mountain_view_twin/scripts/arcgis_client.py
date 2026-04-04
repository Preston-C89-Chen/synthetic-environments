"""
ArcGIS REST API and Overpass API client utilities.

Replaces sodapy for fetching data from ArcGIS Hub (City of Mountain View)
and OpenStreetMap.

Usage:
    from arcgis_client import fetch_all_features, query_overpass
"""

import logging
import time

import geopandas as gpd
import requests
from shapely.geometry import shape, Polygon, LineString, mapping

logger = logging.getLogger(__name__)


def query_feature_layer(url: str, where: str = "1=1",
                        out_fields: str = "*",
                        result_offset: int = 0,
                        result_record_count: int = 2000) -> dict:
    """
    Query a single page from an ArcGIS FeatureServer REST endpoint.

    Args:
        url: FeatureServer query URL.
        where: SQL WHERE clause.
        out_fields: Comma-separated field names or '*'.
        result_offset: Pagination offset.
        result_record_count: Page size.

    Returns:
        GeoJSON FeatureCollection dict.
    """
    params = {
        "where": where,
        "outFields": out_fields,
        "f": "geojson",
        "resultOffset": result_offset,
        "resultRecordCount": result_record_count,
        "outSR": 4326,
    }
    resp = requests.get(url, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


def fetch_all_features(url: str, where: str = "1=1",
                       out_fields: str = "*",
                       page_size: int = 2000) -> gpd.GeoDataFrame:
    """
    Fetch all features from an ArcGIS FeatureServer with pagination.

    Args:
        url: FeatureServer query URL.
        where: SQL WHERE clause.
        out_fields: Fields to retrieve.
        page_size: Records per request.

    Returns:
        GeoDataFrame with all features.
    """
    all_features = []
    offset = 0

    while True:
        logger.info(f"Fetching features offset={offset} page_size={page_size}")
        data = query_feature_layer(url, where, out_fields, offset, page_size)

        features = data.get("features", [])
        if not features:
            break

        all_features.extend(features)
        offset += len(features)
        logger.info(f"  Got {len(features)} features (total: {len(all_features)})")

        if len(features) < page_size:
            break

        time.sleep(0.5)

    if not all_features:
        logger.warning("No features returned from ArcGIS")
        return gpd.GeoDataFrame()

    geojson = {"type": "FeatureCollection", "features": all_features}
    gdf = gpd.GeoDataFrame.from_features(geojson, crs="EPSG:4326")
    logger.info(f"Total features loaded: {len(gdf)}")
    return gdf


def query_overpass(query: str) -> dict:
    """
    Execute an Overpass API query and return raw JSON.

    Args:
        query: Overpass QL query string.

    Returns:
        Overpass JSON response.
    """
    from config import OVERPASS_API_URL

    resp = requests.post(
        OVERPASS_API_URL,
        data={"data": query},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_osm_buildings(bbox: tuple) -> gpd.GeoDataFrame:
    """
    Fetch building footprints from OSM via Overpass API.

    Args:
        bbox: (south, west, north, east) bounding box.

    Returns:
        GeoDataFrame with building polygons.
    """
    south, west, north, east = bbox
    query = f"""
    [out:json][timeout:120];
    (
      way["building"]({south},{west},{north},{east});
    );
    out body geom;
    """
    logger.info(f"Querying Overpass for buildings in bbox {bbox}")
    data = query_overpass(query)

    features = []
    for element in data.get("elements", []):
        if element.get("type") != "way":
            continue
        geom = element.get("geometry", [])
        if len(geom) < 4:
            continue

        coords = [(pt["lon"], pt["lat"]) for pt in geom]
        if coords[0] != coords[-1]:
            coords.append(coords[0])

        tags = element.get("tags", {})
        features.append({
            "osm_id": element["id"],
            "building_type": tags.get("building", "yes"),
            "name": tags.get("name"),
            "levels": _safe_int(tags.get("building:levels")),
            "height": _safe_float(tags.get("height")),
            "geometry": Polygon(coords),
        })

    if not features:
        logger.warning("No buildings returned from Overpass")
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(features, crs="EPSG:4326")
    logger.info(f"Fetched {len(gdf)} buildings from OSM")
    return gdf


def fetch_osm_roads(bbox: tuple) -> gpd.GeoDataFrame:
    """
    Fetch road network from OSM via Overpass API.

    Args:
        bbox: (south, west, north, east) bounding box.

    Returns:
        GeoDataFrame with road LineStrings.
    """
    south, west, north, east = bbox
    query = f"""
    [out:json][timeout:120];
    (
      way["highway"]({south},{west},{north},{east});
    );
    out body geom;
    """
    logger.info(f"Querying Overpass for roads in bbox {bbox}")
    data = query_overpass(query)

    features = []
    for element in data.get("elements", []):
        if element.get("type") != "way":
            continue
        geom = element.get("geometry", [])
        if len(geom) < 2:
            continue

        coords = [(pt["lon"], pt["lat"]) for pt in geom]
        tags = element.get("tags", {})
        features.append({
            "osm_id": element["id"],
            "road_name": tags.get("name"),
            "highway_type": tags.get("highway"),
            "lanes": _safe_int(tags.get("lanes")),
            "surface": tags.get("surface"),
            "geometry": LineString(coords),
        })

    if not features:
        logger.warning("No roads returned from Overpass")
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(features, crs="EPSG:4326")
    logger.info(f"Fetched {len(gdf)} roads from OSM")
    return gdf


def _safe_int(val):
    """Convert to int or return None."""
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _safe_float(val):
    """Convert to float or return None."""
    if val is None:
        return None
    try:
        return float(val.rstrip("m") if isinstance(val, str) else val)
    except (ValueError, TypeError):
        return None
