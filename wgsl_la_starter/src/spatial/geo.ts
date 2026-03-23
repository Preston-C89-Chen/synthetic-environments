import type { LocalPoint, Wgs84Point } from '../data/types';

const EARTH_RADIUS_M = 6378137;
const DEG_TO_RAD = Math.PI / 180;
const RAD_TO_DEG = 180 / Math.PI;

export function wgs84ToLocal(anchor: Wgs84Point, point: Wgs84Point): LocalPoint {
  const dLat = (point.lat - anchor.lat) * DEG_TO_RAD;
  const dLon = (point.lon - anchor.lon) * DEG_TO_RAD;
  const anchorLatRad = anchor.lat * DEG_TO_RAD;

  // Equirectangular approximation: stable for small areas (< ~10 km) and very fast.
  const x = dLon * Math.cos(anchorLatRad) * EARTH_RADIUS_M;
  const y = dLat * EARTH_RADIUS_M;
  const z = point.alt - anchor.alt;

  return { x, y, z };
}

export function localToWgs84(anchor: Wgs84Point, local: LocalPoint): Wgs84Point {
  const anchorLatRad = anchor.lat * DEG_TO_RAD;

  const lat = anchor.lat + (local.y / EARTH_RADIUS_M) * RAD_TO_DEG;
  const lon =
    anchor.lon +
    (local.x / (EARTH_RADIUS_M * Math.cos(anchorLatRad))) * RAD_TO_DEG;

  return {
    lat,
    lon,
    alt: anchor.alt + local.z
  };
}
