"""Import schools / hospitals / clinics / fire stations from OpenStreetMap (Overpass API)
into geo_facilities, used by priority scoring ("near a school/hospital").

    python scripts/import_osm_facilities.py --city Mysuru
    python scripts/import_osm_facilities.py --city Bengaluru

Respects Overpass usage policy: one query per city, identifying User-Agent.
Data (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.database import SessionLocal  # noqa: E402
from app.models import GeoFacility  # noqa: E402
from app.seed import init_db  # noqa: E402

BBOX = {"Mysuru": (12.22, 76.56, 12.38, 76.74), "Bengaluru": (12.83, 77.46, 13.14, 77.78)}
KINDS = {"school": '"amenity"="school"', "hospital": '"amenity"="hospital"', "clinic": '"amenity"="clinic"',
         "fire_station": '"amenity"="fire_station"'}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--city", choices=list(BBOX), required=True)
    a = ap.parse_args()
    s, w, n, e = BBOX[a.city]
    parts = "".join(f"nwr[{v}]({s},{w},{n},{e});" for v in KINDS.values())
    q = f"[out:json][timeout:90];({parts});out center tags;"
    req = urllib.request.Request("https://overpass-api.de/api/interpreter",
                                 data=urllib.parse.urlencode({"data": q}).encode(),
                                 headers={"User-Agent": "CivicGeoAI-MCA-project/1.0"})
    data = json.loads(urllib.request.urlopen(req, timeout=120).read())
    init_db(demo=False)
    added = 0
    with SessionLocal() as db:
        db.query(GeoFacility).filter(GeoFacility.city == a.city).delete()
        for el in data["elements"]:
            tags = el.get("tags", {}); kind = tags.get("amenity")
            lat = el.get("lat") or el.get("center", {}).get("lat"); lon = el.get("lon") or el.get("center", {}).get("lon")
            if kind in KINDS and lat and lon:
                db.add(GeoFacility(name=tags.get("name", kind.replace("_", " ").title())[:200], kind=kind, city=a.city,
                                   latitude=lat, longitude=lon, source="OpenStreetMap (ODbL)")); added += 1
        db.commit()
    print(f"Imported {added} facilities for {a.city}")


if __name__ == "__main__":
    main()
