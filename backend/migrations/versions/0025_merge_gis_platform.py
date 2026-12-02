"""Join the IROKA-enabled GIS and Platform/Move migration streams.

Revision ID: 0025_merge_gis_platform
Revises: 0025_geo_iroka_public_evidence, 0015_move_ride_service_areas
"""
revision = "0025_merge_gis_platform"
down_revision = (
    "0025_geo_iroka_public_evidence",
    "0015_move_ride_service_areas",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
