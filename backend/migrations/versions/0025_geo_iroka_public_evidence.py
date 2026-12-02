"""Expose time-bounded, provenance-complete public geography for IROKA.

Revision ID: 0025_geo_iroka_public_evidence
Revises: 0024_geo_provenance_licensing

The view exposes only sanitized metadata for public features whose source,
license review, evidence and publication are current and explicitly approved.
"""
from alembic import op

revision = "0025_geo_iroka_public_evidence"
down_revision = "0024_geo_provenance_licensing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Unknown provenance is synthetic by default. Existing records therefore
    # remain ineligible for this AI evidence surface until explicitly reviewed.
    op.execute("""
ALTER TABLE geo.data_sources
    ADD COLUMN is_synthetic boolean NOT NULL DEFAULT true
""")
    op.execute("""
ALTER TABLE geo.publications
    ADD COLUMN expires_at timestamptz
""")
    op.execute("""
ALTER TABLE geo.publications
    ADD CONSTRAINT ck_geo_publication_expiry
    CHECK (expires_at IS NULL OR expires_at > published_at)
""")

    op.execute("""
CREATE OR REPLACE VIEW geo_public.iroka_evidence
WITH (security_barrier = true)
AS
WITH published_features AS (
    SELECT 'location'::text AS entity_type, l.id AS entity_id,
           l.source_id, l.geom
    FROM geo_public.locations public_row
    JOIN geo.locations l ON l.id = public_row.id

    UNION ALL
    SELECT 'terminal', t.id, t.source_id, t.geom
    FROM geo_public.terminals public_row
    JOIN geo.terminals t ON t.id = public_row.id

    UNION ALL
    SELECT 'route', r.id, r.source_id, r.geom
    FROM geo_public.routes public_row
    JOIN geo.routes r ON r.id = public_row.id

    UNION ALL
    SELECT 'route_stop', s.id, s.source_id, s.geom
    FROM geo_public.route_stops public_row
    JOIN geo.route_stops s ON s.id = public_row.id

    UNION ALL
    SELECT 'boundary', b.id, b.source_id, b.geom
    FROM geo_public.boundaries public_row
    JOIN geo.boundaries b ON b.id = public_row.id

    UNION ALL
    SELECT 'road', r.id, r.source_id, r.geom
    FROM geo_public.roads public_row
    JOIN geo.roads r ON r.id = public_row.id
)
SELECT
    ('geo:' || f.entity_type || ':' || f.entity_id::text || ':' ||
        p.entity_version::text) AS evidence_ref,
    ds.id::text AS dataset_id,
    ds.license_identifier AS license_id,
    CASE
        WHEN ST_GeometryType(f.geom) = 'ST_Point' THEN 'POINT'
        WHEN ST_GeometryType(f.geom) IN ('ST_LineString', 'ST_MultiLineString')
            THEN 'LINESTRING'
        WHEN ST_GeometryType(f.geom) IN ('ST_Polygon', 'ST_MultiPolygon')
            THEN 'POLYGON'
        ELSE NULL
    END AS geometry_type,
    'PUBLISHED'::text AS publication_status,
    'VERIFIED'::text AS provenance_status,
    'PUBLIC'::text AS classification,
    false AS is_synthetic,
    p.published_at,
    ds.verified_at,
    p.expires_at
FROM published_features f
JOIN geo.data_sources ds ON ds.id = f.source_id
JOIN geo.publications p
  ON p.entity_type = f.entity_type
 AND p.entity_id = f.entity_id
 AND p.source_id = f.source_id
WHERE ds.verification_status = 'verified'
  AND ds.verified_at IS NOT NULL
  AND ds.license_review_status = 'approved'
  AND ds.license_reviewed_at IS NOT NULL
  AND NULLIF(pg_catalog.btrim(ds.license_reviewed_by), '') IS NOT NULL
  AND NULLIF(pg_catalog.btrim(ds.license_identifier), '') IS NOT NULL
  AND pg_catalog.length(ds.license_identifier) <= 64
  AND ds.is_synthetic = false
  AND ST_GeometryType(f.geom) IN (
      'ST_Point', 'ST_LineString', 'ST_MultiLineString',
      'ST_Polygon', 'ST_MultiPolygon'
  )
  AND ds.publication_eligible = true
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND p.expires_at IS NOT NULL
  AND p.expires_at > now()
  AND EXISTS (
      SELECT 1
      FROM geo.source_evidence evidence
      WHERE evidence.source_id = ds.id
        AND evidence.evidence_type IN ('license_document', 'terms_of_use')
        AND (
            NULLIF(pg_catalog.btrim(evidence.evidence_uri), '') IS NOT NULL
            OR evidence.evidence_checksum_sha256 IS NOT NULL
        )
  )
  AND f.geom IS NOT NULL
""")
    op.execute("""
GRANT SELECT ON geo_public.iroka_evidence TO maalenex_geo_public_reader
""")
    op.execute("""
REVOKE ALL ON geo_public.iroka_evidence FROM PUBLIC
""")


def downgrade() -> None:
    op.execute("REVOKE ALL ON geo_public.iroka_evidence FROM maalenex_geo_public_reader")
    op.execute("DROP VIEW IF EXISTS geo_public.iroka_evidence")
    op.execute("ALTER TABLE geo.publications DROP CONSTRAINT IF EXISTS ck_geo_publication_expiry")
    op.execute("ALTER TABLE geo.publications DROP COLUMN IF EXISTS expires_at")
    op.execute("ALTER TABLE geo.data_sources DROP COLUMN IF EXISTS is_synthetic")
