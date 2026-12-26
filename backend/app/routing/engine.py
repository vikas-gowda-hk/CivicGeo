"""Location-aware department routing.

Never invents a department: any missing evidence (unknown road owner, missing
sub-jurisdiction boundary, unverified mapping, near a boundary, city mismatch)
sends the complaint to the admin review queue with the reason recorded.

Assignment here is INTERNAL to CivicGeo AI. It is not an official submission to
a government body unless an authorised external integration confirms delivery.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..gis.geo import locate, nearest_road
from ..models import Department, RoutingRule


@dataclass
class RouteResult:
    outcome: str  # assigned | review | rejected
    department: Department | None
    reason: str
    evidence: dict = field(default_factory=dict)


def _norm(c: str | None) -> str | None:
    return c.strip().lower() if c else None


def route(db: Session, category: str | None, decision: str, lat: float, lon: float,
          declared_city: str | None = None, ai_reason: str | None = None) -> RouteResult:
    loc = locate(db, lat, lon)
    ev = {"location": loc, "category": category, "ai_decision": decision}

    if decision == "reject":
        return RouteResult("rejected", None, "Photo was not recognised as a civic issue.", ev)
    if not loc["city"]:
        return RouteResult("review", None, "Location is outside the configured service areas "
                                           "(currently Bengaluru and Mysuru).", ev)
    if declared_city and _norm(declared_city) != _norm(loc["city"]):
        return RouteResult("review", None, f"Selected city '{declared_city}' does not match the coordinates "
                                           f"({loc['city']}). Not auto-assigned.", ev)
    if decision != "auto" or not category or category == "unknown":
        return RouteResult("review", None, ai_reason or "Category not confirmed by the AI decision engine; "
                                                       "admin must confirm before routing.", ev)
    if not loc["in_core"]:
        return RouteResult("review", None, f"Point is near the edge of the {loc['city']} service area and the "
                                           "boundary used is approximate; jurisdiction must be confirmed.", ev)

    city = loc["city"]
    rules = list(db.scalars(select(RoutingRule).where(RoutingRule.city == city, RoutingRule.category == category)))
    base = next((r for r in rules if r.jurisdiction_id is None), None)
    if base is None:
        return RouteResult("review", None, f"No routing rule configured for {category} in {city}.", ev)

    rule = base
    if base.requires_road_owner:
        seg = nearest_road(db, lat, lon, city)
        ev["road"] = None if seg is None else {"name": seg.name, "owner_type": seg.owner_type, "source": seg.source}
        if seg is None or seg.owner_department_id is None:
            return RouteResult("review", None, "Road ownership at this point is unknown (municipal / PWD / NHAI). "
                                               "Load an official road-ownership layer or assign manually.", ev)
        dept = db.get(Department, seg.owner_department_id)
        return RouteResult("assigned", dept, f"{category} on '{seg.name}' ({seg.owner_type} road) -> {dept.name}.", ev)

    if base.requires_level:
        sub = next((r for r in rules if r.jurisdiction_id == loc.get("corporation_id")), None) \
            if loc.get("corporation_id") else None
        if sub is None:
            return RouteResult("review", None, f"{category} in {city} is handled by the {base.requires_level}-level "
                                               f"body, but no verified {base.requires_level} boundary contains this "
                                               "point. Load official boundaries or assign manually.", ev)
        rule = sub

    if rule.department is None or not rule.verified:
        hint = f" Suggested: {rule.department.name}." if rule.department else ""
        return RouteResult("review", None, f"Department mapping for {category} in {city} is not verified.{hint}"
                                           + (f" Note: {rule.note}" if rule.note else ""), ev)

    ev["rule_id"] = rule.id
    return RouteResult("assigned", rule.department,
                       f"{category} in {city}" + (f" ({loc['corporation']})" if loc.get("corporation") else "")
                       + f" -> {rule.department.name} (verified mapping).", ev)
