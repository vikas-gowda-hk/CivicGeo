"""PostGIS: generated geometry columns + GiST indexes (no-op on SQLite).

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("ALTER TABLE jurisdictions ADD COLUMN geom geometry(Geometry,4326) GENERATED ALWAYS AS "
               "(ST_SetSRID(ST_GeomFromGeoJSON(boundary_geojson),4326)) STORED")
    op.execute("CREATE INDEX ix_jurisdictions_geom ON jurisdictions USING GIST (geom)")
    op.execute("ALTER TABLE road_segments ADD COLUMN geom geometry(Geometry,4326) GENERATED ALWAYS AS "
               "(ST_SetSRID(ST_GeomFromGeoJSON(geometry_geojson),4326)) STORED")
    op.execute("CREATE INDEX ix_road_segments_geom ON road_segments USING GIST (geom)")
    op.execute("ALTER TABLE complaints ADD COLUMN geom geometry(Point,4326) GENERATED ALWAYS AS "
               "(ST_SetSRID(ST_MakePoint(longitude, latitude),4326)) STORED")
    op.execute("CREATE INDEX ix_complaints_geom ON complaints USING GIST (geom)")


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for t in ("jurisdictions", "road_segments", "complaints"):
        op.execute(f"ALTER TABLE {t} DROP COLUMN IF EXISTS geom")
