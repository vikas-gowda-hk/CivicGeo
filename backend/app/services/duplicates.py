"""Duplicate complaint detection.

A candidate is a likely duplicate only if ALL hold: same category, within
duplicate_radius_m, open, within duplicate_window_days. Image (pHash Hamming
distance) and text (TF-IDF cosine) similarity then raise the score. Complaints
are never auto-merged; the citizen/admin is shown suggestions.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import imagehash
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..gis.geo import haversine_m
from ..models import Complaint, ComplaintImage

OPEN = ("submitted", "under_review", "assigned", "acknowledged", "in_progress")


def find(db: Session, category: str | None, lat: float, lon: float, phash: str | None,
         description: str | None, exclude_id: int | None = None) -> list[dict]:
    if not category or category == "unknown":
        return []
    since = datetime.now(timezone.utc) - timedelta(days=settings.duplicate_window_days)
    dlat = settings.duplicate_radius_m / 111_320 * 1.5
    stmt = select(Complaint).where(Complaint.category == category, Complaint.status.in_(OPEN),
                                   Complaint.created_at >= since, Complaint.latitude.between(lat - dlat, lat + dlat))
    out = []
    for c in db.scalars(stmt):
        if c.id == exclude_id:
            continue
        d = haversine_m(lat, lon, c.latitude, c.longitude)
        if d > settings.duplicate_radius_m:
            continue
        score, why = 0.5 * (1 - d / settings.duplicate_radius_m), [f"{d:.0f} m away, same category"]
        img = db.scalar(select(ComplaintImage).where(ComplaintImage.complaint_id == c.id,
                                                     ComplaintImage.kind == "report"))
        if phash and img and img.phash:
            ham = imagehash.hex_to_hash(phash) - imagehash.hex_to_hash(img.phash)
            if ham <= 12:
                score += 0.3 * (1 - ham / 12); why.append(f"similar photo (pHash distance {ham})")
        if description and c.description:
            try:
                m = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform([description, c.description])
                sim = float(cosine_similarity(m[0], m[1])[0, 0])
                if sim >= 0.3:
                    score += 0.2 * sim; why.append(f"similar description ({sim:.2f})")
            except ValueError:
                pass
        out.append({"id": c.id, "tracking_id": c.tracking_id, "score": round(score, 3), "distance_m": round(d),
                    "status": c.status, "reasons": why})
    return sorted(out, key=lambda x: -x["score"])[:5]
