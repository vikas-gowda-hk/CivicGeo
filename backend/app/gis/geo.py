"""Geographic intelligence.

On PostgreSQL+PostGIS every spatial predicate runs in the database
(ST_Contains / ST_DWithin on geography). On SQLite (dev) the same predicates are
evaluated with Shapely so behaviour is identical in tests.
"""
from __future__ import annotations

import json
import math

from shapely.geometry import Point, shape
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..models import GeoFacility, Jurisdiction, RoadSegment

EARTH_R = 6371008.8


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(math.sqrt(a))


def validate_coords(lat: float, lon: float) -> None:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude/longitude out of range")
    if lat == 0 and lon == 0:
        raise ValueError("Coordinates (0,0) are not a valid complaint location")


def containing(db: Session, lat: float, lon: float, level: str | None = None) -> list[Jurisdiction]:
    if settings.is_postgres:
        q = ("SELECT id FROM jurisdictions WHERE ST_Contains(geom,"
             " ST_SetSRID(ST_MakePoint(:lon,:lat),4326))" + (" AND level=:level" if level else ""))
        ids = [r[0] for r in db.execute(text(q), {"lat": lat, "lon": lon, "level": level})]
        return list(db.scalars(select(Jurisdiction).where(Jurisdiction.id.in_(ids)))) if ids else []
    pt = Point(lon, lat)
    stmt = select(Jurisdiction) if level is None else select(Jurisdiction).where(Jurisdiction.level == level)
    return [j for j in db.scalars(stmt) if shape(json.loads(j.boundary_geojson)).contains(pt)]


def locate(db: Session, lat: float, lon: float) -> dict:
    found = containing(db, lat, lon)
    by_level = {}
    for j in found:
        by_level.setdefault(j.level, j)
    extent = by_level.get("city_extent")
    core = by_level.get("city_core")
    return {
        "city": (extent or core).city if (extent or core) else None,
        "district": (extent or core).district if (extent or core) else None,
        "state": "Karnataka" if (extent or core) else None,
        "in_core": core is not None,
        "boundary_verified": bool(core and core.boundary_verified),
        "corporation": by_level["corporation"].name if "corporation" in by_level else None,
        "corporation_id": by_level["corporation"].id if "corporation" in by_level else None,
        "ward": by_level["ward"].name if "ward" in by_level else None,
        "matched": [{"id": j.id, "name": j.name, "level": j.level, "verified": j.boundary_verified} for j in found],
    }


def nearest_road(db: Session, lat: float, lon: float, city: str, max_m: float = 30.0) -> RoadSegment | None:
    if settings.is_postgres:
        q = text("SELECT id FROM road_segments WHERE city=:city AND ST_DWithin("
                 "geom::geography,"
                 "ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography,:d) ORDER BY ST_Distance("
                 "geom::geography,"
                 "ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography) LIMIT 1")
        r = db.execute(q, {"city": city, "lat": lat, "lon": lon, "d": max_m}).first()
        return db.get(RoadSegment, r[0]) if r else None
    best, best_d = None, max_m
    deg_per_m = 1 / 111_320
    pt = Point(lon, lat)
    for seg in db.scalars(select(RoadSegment).where(RoadSegment.city == city)):
        d_deg = shape(json.loads(seg.geometry_geojson)).distance(pt)
        d = d_deg / deg_per_m  # adequate at city scale near the equator (~13°N)
        if d <= best_d:
            best, best_d = seg, d
    return best


def nearby_facilities(db: Session, lat: float, lon: float, radius_m: float = 300) -> list[dict]:
    out = []
    dlat = radius_m / 111_320
    stmt = select(GeoFacility).where(GeoFacility.latitude.between(lat - dlat, lat + dlat))
    for f in db.scalars(stmt):
        d = haversine_m(lat, lon, f.latitude, f.longitude)
        if d <= radius_m:
            out.append({"name": f.name, "kind": f.kind, "distance_m": round(d)})
    return sorted(out, key=lambda x: x["distance_m"])


def circle_polygon(lat: float, lon: float, radius_m: float, n: int = 48) -> dict:
    """Approximate circle polygon (used ONLY for seeded, clearly-labelled approximate city extents)."""
    coords = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        dlat = radius_m * math.cos(a) / 111_320
        dlon = radius_m * math.sin(a) / (111_320 * math.cos(math.radians(lat)))
        coords.append([round(lon + dlon, 6), round(lat + dlat, 6)])
    return {"type": "Polygon", "coordinates": [coords]}
