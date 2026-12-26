"""Create tables, load jurisdiction/department config and demo accounts.

Usage:  python -m app.seed            (idempotent)
Demo passwords come from CIVICGEO_DEMO_PASSWORD (default 'Demo@12345' for local use only).
"""
from __future__ import annotations

import json
import os

from sqlalchemy import select

from .authentication.security import hash_password
from .config import settings
from .database import Base, SessionLocal, engine
from .gis.geo import circle_polygon
from .models import Department, DepartmentOfficer, Jurisdiction, Role, RoutingRule, User


def load_config(db, cfg: dict) -> None:
    for c in cfg["cities"]:
        for level, r in (("city_core", c["core_radius_m"]), ("city_extent", c["extent_radius_m"])):
            name = f"{c['city']} ({level})"
            if not db.scalar(select(Jurisdiction).where(Jurisdiction.name == name)):
                db.add(Jurisdiction(name=name, level=level, city=c["city"], district=c["district"],
                                    boundary_geojson=json.dumps(circle_polygon(*c["center"], r)),
                                    boundary_source=c["boundary_source"], boundary_verified=False))
    for d in cfg["departments"]:
        dep = db.scalar(select(Department).where(Department.code == d["code"]))
        if not dep:
            db.add(Department(**d))
    db.flush()
    codes = {d.code: d for d in db.scalars(select(Department))}
    for r in cfg["rules"]:
        exists = db.scalar(select(RoutingRule).where(RoutingRule.city == r["city"], RoutingRule.category == r["category"],
                                                    RoutingRule.jurisdiction_id.is_(None)))
        if exists:
            continue
        dep = codes.get(r.get("department")) if r.get("department") else None
        db.add(RoutingRule(city=r["city"], category=r["category"], department_id=dep.id if dep else None,
                           requires_level=r.get("requires_level"), requires_road_owner=r.get("requires_road_owner", False),
                           verified=r.get("verified", False), note=r.get("note")))


DEMO_OFFICERS = [("officer.bescom@civicgeo.local", "BESCOM"), ("officer.bwssb@civicgeo.local", "BWSSB"),
                 ("officer.cesc@civicgeo.local", "CESC"), ("officer.mccswm@civicgeo.local", "MCC-SWM"),
                 ("officer.mccwater@civicgeo.local", "MCC-WATER"), ("officer.mccelec@civicgeo.local", "MCC-ELEC"),
                 ("officer.mccengg@civicgeo.local", "MCC-ENGG"), ("officer.gbacentral@civicgeo.local", "GBA-CENTRAL")]


def seed_demo_users(db) -> None:
    pw = hash_password(os.getenv("CIVICGEO_DEMO_PASSWORD", "Demo@12345"))
    roles = {r.name: r for r in db.scalars(select(Role))}

    def mk(email, name, role):
        u = db.scalar(select(User).where(User.email == email))
        if not u:
            u = User(email=email, full_name=name, password_hash=pw, role_id=roles[role].id)
            db.add(u); db.flush()
        return u

    mk("admin@civicgeo.local", "System Administrator", "admin")
    mk("citizen@civicgeo.local", "Demo Citizen", "citizen")
    for email, code in DEMO_OFFICERS:
        dep = db.scalar(select(Department).where(Department.code == code))
        u = mk(email, f"Officer {code}", "officer")
        if not db.scalar(select(DepartmentOfficer).where(DepartmentOfficer.user_id == u.id)):
            db.add(DepartmentOfficer(user_id=u.id, department_id=dep.id, designation="Assistant Engineer"))


def init_db(demo: bool = True) -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for r in ("citizen", "officer", "admin"):
            if not db.scalar(select(Role).where(Role.name == r)):
                db.add(Role(name=r))
        db.flush()
        load_config(db, json.loads(settings.jurisdiction_file.read_text(encoding="utf-8")))
        if demo:
            seed_demo_users(db)
        db.commit()


if __name__ == "__main__":
    init_db(demo=os.getenv("CIVICGEO_SEED_DEMO", "true").lower() == "true")
    print("Database initialised.")
