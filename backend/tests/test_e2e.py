"""Mandatory end-to-end scenarios (numbering follows the project spec, section 21)."""
from __future__ import annotations

from conftest import BLR, MYS, photo, submit, token


def _dept(r):
    return r.json()["complaint"]["department"]


def test_01_pothole_causing_traffic_is_pothole(client, citizen):
    r = submit(client, citizen, "pothole", *MYS, desc="Pothole causing huge traffic", seed=1)
    assert r.status_code == 201, r.text
    a = r.json()["analysis"]
    assert a["text"]["category"] == "pothole"           # NLP: cause, not consequence
    assert a["final"]["category"] == "pothole" and a["final"]["decision"] == "auto"
    assert r.json()["complaint"]["category"] == "pothole"
    # no official road-ownership layer loaded -> must not guess PWD/municipal
    assert a["routing"]["outcome"] == "review" and "ownership" in a["routing"]["reason"]


def test_01b_pothole_routes_when_road_owner_known(client, citizen, admin):
    lat, lon = MYS
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {
        "name": "Test municipal road", "owner_type": "municipal", "department_code": "MCC-ENGG"},
        "geometry": {"type": "LineString", "coordinates": [[lon - 0.01, lat + 0.003], [lon + 0.01, lat + 0.003]]}}]}
    assert client.post("/api/admin/roads/geojson", headers=admin,
                       json={"city": "Mysuru", "source": "TEST FIXTURE road layer", "feature_collection": fc}).status_code == 200
    r = submit(client, citizen, "pothole", lat + 0.003, lon, desc="deep pothole", seed=2)
    assert r.json()["analysis"]["routing"]["outcome"] == "assigned"
    assert "Engineering" in _dept(r)


def test_02_garbage_mysuru_to_swm(client, citizen):
    r = submit(client, citizen, "garbage", MYS[0] + 0.01, MYS[1], desc="Garbage has accumulated near our school", seed=3)
    assert r.json()["complaint"]["category"] == "garbage"
    assert _dept(r) == "MCC - Solid Waste Management"
    assert r.json()["complaint"]["status"] == "assigned"


def test_03_water_leak_bengaluru_to_bwssb(client, citizen):
    r = submit(client, citizen, "water_leakage", *BLR, desc="Water is leaking from a broken pipe", seed=4)
    assert _dept(r).startswith("BWSSB")


def test_04_electrical_bengaluru_to_bescom(client, citizen):
    r = submit(client, citizen, "electrical", BLR[0] + 0.02, BLR[1], desc="An electrical pole has fallen across the road", seed=5)
    assert _dept(r).startswith("BESCOM")


def test_05_traffic_signal_category_and_unverified_routing(client, citizen):
    r = submit(client, citizen, "traffic_signal", *BLR, desc="The traffic signal is not working", seed=6)
    c = r.json()["complaint"]
    assert c["category"] == "traffic_signal" and c["needs_review"] is True
    assert "not verified" in r.json()["analysis"]["routing"]["reason"]


def test_06_same_category_two_cities_different_departments(client, citizen, admin):
    b = submit(client, citizen, "electrical", BLR[0] - 0.02, BLR[1] + 0.01, seed=7)
    m = submit(client, citizen, "electrical", MYS[0] - 0.01, MYS[1], seed=8)
    assert _dept(b).startswith("BESCOM") and _dept(m).startswith("CESC")
    # Bengaluru garbage depends on which of the 5 corporations -> review until boundaries loaded
    g1 = submit(client, citizen, "garbage", BLR[0] + 0.005, BLR[1] + 0.005, seed=9)
    assert g1.json()["analysis"]["routing"]["outcome"] == "review"
    lat, lon = BLR
    poly = [[lon - 0.03, lat - 0.03], [lon + 0.03, lat - 0.03], [lon + 0.03, lat + 0.03], [lon - 0.03, lat + 0.03], [lon - 0.03, lat - 0.03]]
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "Bengaluru Central"},
                                                     "geometry": {"type": "Polygon", "coordinates": [poly]}}]}
    r = client.post("/api/admin/jurisdictions/geojson", headers=admin, json={
        "city": "Bengaluru", "level": "corporation", "source": "TEST FIXTURE polygon", "feature_collection": fc})
    assert r.status_code == 200, r.text
    g2 = submit(client, citizen, "garbage", BLR[0] + 0.006, BLR[1] + 0.004, seed=10)
    assert _dept(g2) == "Bengaluru Central City Corporation"


def test_07_unrelated_photo_rejected_and_not_stored(client, citizen):
    before = len(client.get("/api/complaints/mine", headers=citizen).json())
    r = submit(client, citizen, "unknown", *BLR, desc="nice selfie", seed=11)
    assert r.status_code == 422
    assert r.json()["detail"]["analysis"]["final"]["decision"] == "reject"
    assert len(client.get("/api/complaints/mine", headers=citizen).json()) == before


def test_08_pothole_photo_unrelated_description_needs_review(client, citizen):
    r = submit(client, citizen, "pothole", *MYS, desc="I want to apply for a job", seed=12)
    a = r.json()["analysis"]
    assert a["final"]["decision"] == "clarify"
    assert r.json()["complaint"]["needs_review"] is True and r.json()["complaint"]["department"] is None


def test_09_10_11_officer_flow_and_isolation(client, citizen):
    r = submit(client, citizen, "streetlight", MYS[0], MYS[1] + 0.01, desc="streetlight not working for 3 days", seed=13)
    cid = r.json()["complaint"]["id"]
    off = token(client, "officer.mccelec@civicgeo.local")
    ids = [c["id"] for c in client.get("/api/officer/complaints", headers=off).json()]
    assert cid in ids                                                     # 9
    for s in ("acknowledged", "in_progress"):
        assert client.post(f"/api/officer/complaints/{cid}/status", headers=off, json={"status": s}).status_code == 200
    rr = client.post(f"/api/officer/complaints/{cid}/resolve", headers=off, data={"remarks": "Replaced LED fitting"},
                     files={"image": ("after.jpg", photo("streetlight", 99), "image/jpeg")})
    assert rr.status_code == 200, rr.text
    mine = client.get(f"/api/complaints/{cid}", headers=citizen).json()
    assert mine["status"] == "resolved" and [h["to"] for h in mine["history"]][-1] == "resolved"   # 10
    assert any("resolved" in n["message"] for n in client.get("/api/notifications", headers=citizen).json())
    other = token(client, "officer.bescom@civicgeo.local")
    assert client.get(f"/api/complaints/{cid}", headers=other).status_code == 404                  # 11
    assert client.post(f"/api/officer/complaints/{cid}/status", headers=other, json={"status": "in_progress"}).status_code == 404
    assert cid not in [c["id"] for c in client.get("/api/officer/complaints", headers=other).json()]
    fb = client.post(f"/api/complaints/{cid}/feedback", headers=citizen, json={"rating": 5, "comment": "Fixed"})
    assert fb.json()["status"] == "closed"


def test_12_uncertain_jurisdiction_goes_to_review(client, citizen):
    edge = submit(client, citizen, "electrical", BLR[0] + 0.12, BLR[1], seed=14)        # ~13 km out
    assert edge.json()["analysis"]["routing"]["outcome"] == "review"
    outside = submit(client, citizen, "electrical", 15.3647, 75.1240, seed=15)           # Hubballi: not configured
    assert "outside" in outside.json()["analysis"]["routing"]["reason"]
    mismatch = submit(client, citizen, "electrical", *MYS, city="Bengaluru", seed=16)
    assert "does not match" in mismatch.json()["analysis"]["routing"]["reason"]


def test_13_duplicate_detection(client, citizen):
    lat, lon = MYS[0] - 0.015, MYS[1] + 0.012
    a = submit(client, citizen, "water_leakage", lat, lon, desc="pipe burst water flowing on road", seed=20)
    b = submit(client, citizen, "water_leakage", lat + 0.0001, lon, desc="pipe burst and water flowing on the road", seed=20)
    assert b.json()["analysis"]["duplicates"][0]["id"] == a.json()["complaint"]["id"]
    assert b.json()["complaint"]["duplicate_of_id"] == a.json()["complaint"]["id"]
    far = submit(client, citizen, "water_leakage", lat + 0.01, lon, seed=21)   # ~1.1 km away: not a duplicate
    assert far.json()["complaint"]["duplicate_of_id"] is None


def test_14_map_endpoints(client, citizen):
    loc = client.get("/api/meta/locate", params={"lat": MYS[0], "lon": MYS[1]}, headers=citizen).json()
    assert loc["city"] == "Mysuru" and loc["in_core"] is True
    gj = client.get("/api/meta/jurisdictions.geojson", headers=citizen).json()
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) >= 4
    assert len(client.get("/api/meta/heatmap", headers=citizen).json()) > 0
    assert client.get("/api/meta/locate", params={"lat": 123, "lon": 0}, headers=citizen).status_code == 422


def test_15_persistence_after_restart(client, citizen):
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session
    from app.config import settings
    from app.models import Complaint
    n_api = len(client.get("/api/complaints/mine", headers=citizen).json())
    fresh = create_engine(settings.database_url)        # brand-new connection pool = simulated restart
    with Session(fresh) as s:
        assert s.scalar(select(func.count()).select_from(Complaint)) >= n_api > 0
    fresh.dispose()
