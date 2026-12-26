"""Single source of truth for civic issue categories.

Used by dataset preparation, training, inference, database records, routing
rules and the frontend (served via GET /api/meta/categories).
"""
from __future__ import annotations

CATEGORIES: list[dict] = [
    {"key": "pothole", "label": "Pothole", "severity": 3, "safety": 3},
    {"key": "damaged_road", "label": "Damaged road", "severity": 2, "safety": 2},
    {"key": "garbage", "label": "Garbage accumulation", "severity": 2, "safety": 1},
    {"key": "water_leakage", "label": "Water pipeline leakage", "severity": 2, "safety": 1},
    {"key": "sewage_overflow", "label": "Drainage / sewage overflow", "severity": 3, "safety": 2},
    {"key": "streetlight", "label": "Damaged streetlight", "severity": 2, "safety": 2},
    {"key": "electrical", "label": "Electrical pole / infrastructure", "severity": 4, "safety": 4},
    {"key": "traffic_signal", "label": "Traffic signal malfunction", "severity": 3, "safety": 3},
    {"key": "fallen_tree", "label": "Fallen tree / dangerous branch", "severity": 3, "safety": 3},
    {"key": "flooding", "label": "Flooding / waterlogging", "severity": 3, "safety": 3},
    {"key": "public_infrastructure", "label": "Damaged public infrastructure", "severity": 2, "safety": 2},
    {"key": "unknown", "label": "Unknown / unrelated", "severity": 0, "safety": 0},
]

KEYS: list[str] = [c["key"] for c in CATEGORIES]
CIVIC_KEYS: list[str] = [k for k in KEYS if k != "unknown"]
BY_KEY: dict[str, dict] = {c["key"]: c for c in CATEGORIES}


def label(key: str) -> str:
    return BY_KEY.get(key, {"label": key})["label"]
