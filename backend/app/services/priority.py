"""Explainable rule-based priority scoring (NOT a trained model).

score = severity*8 + safety*7 + critical-facility bonus + traffic bonus
        + duplicate reports bonus + age bonus, clipped to 0..100
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..ml.categories import BY_KEY

ROAD_CATS = {"pothole", "damaged_road", "traffic_signal", "fallen_tree", "flooding", "electrical"}
TRAFFIC_WORDS = ("traffic", "jam", "main road", "highway", "junction", "circle", "accident", "ಟ್ರಾಫಿಕ್")


def assess(category: str | None, description: str | None, facilities: list[dict],
           duplicate_count: int = 0, created_at: datetime | None = None) -> dict:
    reasons, score = [], 0.0
    meta = BY_KEY.get(category or "unknown", BY_KEY["unknown"])
    if meta["severity"]:
        score += meta["severity"] * 8; reasons.append(f"Issue severity {meta['severity']}/4 (+{meta['severity']*8})")
    if meta["safety"]:
        score += meta["safety"] * 7; reasons.append(f"Safety risk {meta['safety']}/4 (+{meta['safety']*7})")
    crit = [f for f in facilities if f["kind"] in ("school", "hospital", "clinic", "fire_station")]
    if crit:
        b = 15 if crit[0]["distance_m"] <= 150 else 8
        score += b; reasons.append(f"Near {crit[0]['kind']} '{crit[0]['name']}' ({crit[0]['distance_m']} m) (+{b})")
    text = (description or "").lower()
    if category in ROAD_CATS and any(w in text for w in TRAFFIC_WORDS):
        score += 8; reasons.append("Reported traffic disruption (+8)")
    if duplicate_count:
        b = min(15, duplicate_count * 5); score += b; reasons.append(f"{duplicate_count} duplicate report(s) (+{b})")
    if created_at:
        ca = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - ca).days
        if days >= 3:
            b = min(10, days); score += b; reasons.append(f"Open {days} days (+{b})")
    score = max(0.0, min(100.0, score))
    level = "critical" if score >= 60 else "high" if score >= 45 else "medium" if score >= 25 else "low"
    return {"score": round(score, 1), "level": level, "reasons": reasons}
