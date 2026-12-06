"""Join the GIS, Platform/Move and Cargo migration streams.

Revision ID: 0026_merge_three_streams
Revises: 0025_merge_gis_platform, 0024_cargo_retention_replacement
"""
revision = "0026_merge_three_streams"
down_revision = (
    "0025_merge_gis_platform",
    "0024_cargo_retention_replacement",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
