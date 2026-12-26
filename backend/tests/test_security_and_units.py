from __future__ import annotations

from conftest import BLR, photo, submit, token


def test_auth_required_and_roles(client, citizen):
    assert client.get("/api/complaints/mine").status_code == 401
    assert client.get("/api/admin/stats", headers=citizen).status_code == 403
    assert client.post("/api/auth/login", data={"username": "citizen@civicgeo.local", "password": "wrong"}).status_code == 401


def test_register_validation(client):
    assert client.post("/api/auth/register", json={"email": "a@b.com", "full_name": "X Y", "password": "short"}).status_code == 422
    r = client.post("/api/auth/register", json={"email": "new.user@example.com", "full_name": "New User", "password": "Secret123"})
    assert r.status_code == 201 and r.json()["role"] == "citizen"
    assert client.post("/api/auth/register", json={"email": "new.user@example.com", "full_name": "New User", "password": "Secret123"}).status_code == 409


def test_upload_validation(client, citizen):
    r = client.post("/api/complaints", headers=citizen, data={"latitude": "12.97", "longitude": "77.59"},
                    files={"image": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415
    r = client.post("/api/complaints", headers=citizen, data={"latitude": "12.97", "longitude": "77.59"},
                    files={"image": ("x.jpg", b"not really a jpeg", "image/jpeg")})
    assert r.status_code == 400
    r = client.post("/api/complaints", headers=citizen, data={"latitude": "0", "longitude": "0"},
                    files={"image": ("x.jpg", photo("pothole"), "image/jpeg")})
    assert r.status_code == 422


def test_citizen_cannot_see_others(client, citizen):
    r = client.post("/api/auth/register", json={"email": "other@example.com", "full_name": "Other", "password": "Secret123"})
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    cid = submit(client, citizen, "electrical", *BLR, seed=30).json()["complaint"]["id"]
    assert client.get(f"/api/complaints/{cid}", headers=other).status_code == 404


def test_admin_review_reassign_and_correction(client, citizen, admin):
    r = submit(client, citizen, "traffic_signal", *BLR, desc="signal broken", seed=31)
    cid = r.json()["complaint"]["id"]
    q = client.get("/api/admin/complaints", params={"review": True}, headers=admin).json()
    assert cid in [c["id"] for c in q]
    deps = {d["code"]: d["id"] for d in client.get("/api/admin/departments", headers=admin).json()}
    rr = client.post(f"/api/admin/complaints/{cid}/reassign", headers=admin,
                     json={"department_id": deps["GBA-CENTRAL"], "category": "streetlight", "note": "Is a streetlight"})
    assert rr.status_code == 200 and rr.json()["category"] == "streetlight" and rr.json()["needs_review"] is False
    assert any(c["complaint_id"] == cid for c in client.get("/api/admin/corrections", headers=admin).json())
    assert any(a["action"] == "reassign" for a in client.get("/api/admin/audit", headers=admin).json())
    off = token(client, "officer.gbacentral@civicgeo.local")
    assert cid in [c["id"] for c in client.get("/api/officer/complaints", headers=off).json()]
    assert client.get("/api/admin/export.csv", headers=admin).text.startswith("tracking_id")


def test_model_unavailable_goes_to_review(monkeypatch):
    from app.ml import fusion
    d = fusion.decide({"status": "model_unavailable"}, {"status": "ok", "category": "pothole", "confidence": 0.9,
                                                        "probabilities": {"pothole": 0.9}})
    assert d["decision"] == "review"


def test_fusion_scenarios():
    from app.ml.fusion import decide
    img = {"status": "ok", "category": "pothole", "confidence": 0.95, "probabilities": {"pothole": 0.95, "garbage": 0.05}}
    agree = {"status": "ok", "category": "pothole", "confidence": 0.8, "probabilities": {"pothole": 0.8, "garbage": 0.2}}
    clash = {"status": "ok", "category": "garbage", "confidence": 0.9, "probabilities": {"pothole": 0.1, "garbage": 0.9}}
    assert decide(img, agree)["decision"] == "auto"
    assert decide(img, clash)["decision"] == "clarify"
    assert decide(img, {"status": "no_text"})["decision"] == "auto"
    low = dict(img, confidence=0.5)
    assert decide(low, {"status": "no_text"})["decision"] == "review"
    assert decide({"status": "rejected", "explanation": "x"}, agree)["decision"] == "reject"


def test_cause_clause():
    from app.ml.nlp import cause_clause, classify_text
    assert cause_clause("Pothole causing huge traffic") == "Pothole"
    assert cause_clause("traffic jam because of pothole") == "pothole"
    assert classify_text("A pothole is causing heavy traffic")["category"] == "pothole"
    assert classify_text("The traffic signal is not working")["category"] == "traffic_signal"


def test_priority_explainable():
    from app.services.priority import assess
    p = assess("electrical", "pole fell on main road, traffic", [{"kind": "school", "name": "X", "distance_m": 80}], 2)
    assert p["level"] == "critical" and any("school" in r for r in p["reasons"])
    assert assess("garbage", None, [], 0)["level"] in ("low", "medium")
