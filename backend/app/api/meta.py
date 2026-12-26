from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..authentication.security import current_user
from ..database import get_db
from ..gis.geo import locate, nearby_facilities
from ..ml.categories import CATEGORIES
from ..ml.image import get_image_classifier
from ..ml.nlp import get_text_classifier
from ..models import Complaint, Jurisdiction, User

router = APIRouter(prefix="/api/meta", tags=["meta"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    img, nlp = get_image_classifier(), get_text_classifier()
    return {"status": "ok", "database": "ok",
            "image_model": {"loaded": img is not None, "version": img.version if img else None},
            "nlp_model": {"loaded": nlp is not None, "version": nlp.version if nlp else None}}


@router.get("/categories")
def categories():
    return CATEGORIES


@router.get("/models")
def model_info(user: User = Depends(current_user)):
    img, nlp = get_image_classifier(), get_text_classifier()
    return {"image": {"loaded": bool(img), "version": img.version if img else None,
                      "metrics": img.meta.get("test_metrics") if img else None},
            "nlp": {"loaded": bool(nlp), "version": nlp.version if nlp else None,
                    "metrics": nlp.metrics if nlp else None}}


@router.get("/locate")
def where(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
          user: User = Depends(current_user), db: Session = Depends(get_db)):
    loc = locate(db, lat, lon)
    loc["facilities"] = nearby_facilities(db, lat, lon)
    return loc


@router.get("/jurisdictions.geojson")
def jurisdictions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": json.loads(j.boundary_geojson),
         "properties": {"id": j.id, "name": j.name, "level": j.level, "city": j.city,
                        "verified": j.boundary_verified, "source": j.boundary_source}}
        for j in db.scalars(select(Jurisdiction))]}


@router.get("/heatmap")
def heatmap(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Aggregated points only (no ids / personal data) for public-style heatmaps."""
    rows = db.execute(select(Complaint.latitude, Complaint.longitude, Complaint.priority_score)).all()
    return [[round(a, 4), round(b, 4), max(0.2, (s or 0) / 100)] for a, b, s in rows]
