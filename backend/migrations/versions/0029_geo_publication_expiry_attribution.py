"""Enforce publication expiry across public geography and expose attribution.

Revision ID: 0029_geo_publication_expiry_attribution
Revises: 0028_mitp_runtime_security

Expired and revoked publications must disappear from every public spatial
view. Attribution metadata is exposed only for currently visible features.
"""
from alembic import op

revision = "0029_geo_publication_expiry_attribution"
down_revision = "0028_mitp_runtime_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep the public feature contracts stable while making expiry a universal
    # publication condition, not merely an IROKA evidence-view condition.
    op.execute("""
CREATE OR REPLACE VIEW geo_public.locations
WITH (security_barrier = true)
AS
SELECT l.id, l.name, l.location_type, l.geom
FROM geo.locations l
JOIN geo.data_sources ds ON ds.id = l.source_id
JOIN geo.publications p
  ON p.entity_type = 'location'
 AND p.entity_id = l.id
 AND p.source_id = l.source_id
WHERE l.status = 'published'
  AND l.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND (p.expires_at IS NULL OR p.expires_at > now())
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.terminals
WITH (security_barrier = true)
AS
SELECT t.id, t.location_id, t.name, t.geom
FROM geo.terminals t
JOIN geo.data_sources ds ON ds.id = t.source_id
JOIN geo_public.locations pl ON pl.id = t.location_id
JOIN geo.publications p
  ON p.entity_type = 'terminal'
 AND p.entity_id = t.id
 AND p.source_id = t.source_id
WHERE t.status = 'published'
  AND t.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND (p.expires_at IS NULL OR p.expires_at > now())
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.routes
WITH (security_barrier = true)
AS
SELECT r.id, r.code, r.origin_location_id, r.destination_location_id, r.geom
FROM geo.routes r
JOIN geo.data_sources ds ON ds.id = r.source_id
JOIN geo_public.locations origin_public ON origin_public.id = r.origin_location_id
JOIN geo_public.locations destination_public ON destination_public.id = r.destination_location_id
JOIN geo.publications p
  ON p.entity_type = 'route'
 AND p.entity_id = r.id
 AND p.source_id = r.source_id
WHERE r.status = 'published'
  AND r.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND (p.expires_at IS NULL OR p.expires_at > now())
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.route_stops
WITH (security_barrier = true)
AS
SELECT s.id, s.route_id, s.location_id, s.terminal_id, s.sequence_number,
       s.geom, s.boarding_allowed, s.alighting_allowed
FROM geo.route_stops s
JOIN geo.data_sources ds ON ds.id = s.source_id
JOIN geo.publications sp
  ON sp.entity_type = 'route_stop'
 AND sp.entity_id = s.id
 AND sp.source_id = s.source_id
JOIN geo_public.routes pr ON pr.id = s.route_id
JOIN geo_public.locations pl ON pl.id = s.location_id
LEFT JOIN geo_public.terminals pt ON pt.id = s.terminal_id
WHERE (s.terminal_id IS NULL OR pt.id IS NOT NULL)
  AND s.status = 'published'
  AND s.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND sp.status = 'published'
  AND sp.revoked_at IS NULL
  AND (sp.expires_at IS NULL OR sp.expires_at > now())
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.boundaries
WITH (security_barrier = true)
AS
SELECT b.id, b.code, b.name, b.boundary_type, b.geom
FROM geo.boundaries b
JOIN geo.data_sources ds ON ds.id = b.source_id
JOIN geo.publications p
  ON p.entity_type = 'boundary'
 AND p.entity_id = b.id
 AND p.source_id = b.source_id
WHERE b.status = 'published'
  AND b.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND (p.expires_at IS NULL OR p.expires_at > now())
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.roads
WITH (security_barrier = true)
AS
SELECT r.id, r.road_class, r.name, r.geom
FROM geo.roads r
JOIN geo.data_sources ds ON ds.id = r.source_id
JOIN geo.publications p
  ON p.entity_type = 'road'
 AND p.entity_id = r.id
 AND p.source_id = r.source_id
WHERE r.status = 'active'
  AND r.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
  AND (p.expires_at IS NULL OR p.expires_at > now())
""")

    # Derive attribution only from features that survive the public views.
    # Tenant IDs, actor IDs, credentials and internal source-evidence URIs are
    # deliberately excluded from this public metadata surface.
    op.execute("""
CREATE OR REPLACE VIEW geo_public.source_attributions
WITH (security_barrier = true)
AS
WITH visible_features AS (
    SELECT 'location'::text AS entity_type, l.id AS entity_id, l.source_id
    FROM geo_public.locations public_row
    JOIN geo.locations l ON l.id = public_row.id

    UNION ALL
    SELECT 'terminal', t.id, t.source_id
    FROM geo_public.terminals public_row
    JOIN geo.terminals t ON t.id = public_row.id

    UNION ALL
    SELECT 'route', r.id, r.source_id
    FROM geo_public.routes public_row
    JOIN geo.routes r ON r.id = public_row.id

    UNION ALL
    SELECT 'route_stop', s.id, s.source_id
    FROM geo_public.route_stops public_row
    JOIN geo.route_stops s ON s.id = public_row.id

    UNION ALL
    SELECT 'boundary', b.id, b.source_id
    FROM geo_public.boundaries public_row
    JOIN geo.boundaries b ON b.id = public_row.id

    UNION ALL
    SELECT 'road', r.id, r.source_id
    FROM geo_public.roads public_row
    JOIN geo.roads r ON r.id = public_row.id
),
distinct_features AS (
    SELECT DISTINCT entity_type, entity_id, source_id
    FROM visible_features
)
SELECT
    ds.provider,
    ds.source_name,
    ds.source_uri,
    ds.source_version,
    ds.license_identifier,
    ds.license_name,
    ds.license_uri,
    ds.attribution_text,
    ds.source_srid,
    ds.collected_at,
    ds.verified_at,
    ds.license_reviewed_at,
    count(*)::integer AS published_feature_count
FROM distinct_features f
JOIN geo.data_sources ds ON ds.id = f.source_id
WHERE ds.verification_status = 'verified'
  AND ds.verified_at IS NOT NULL
  AND ds.license_review_status = 'approved'
  AND ds.license_reviewed_at IS NOT NULL
  AND NULLIF(pg_catalog.btrim(ds.license_reviewed_by), '') IS NOT NULL
  AND ds.publication_eligible
GROUP BY
    ds.provider, ds.source_name, ds.source_uri, ds.source_version,
    ds.license_identifier, ds.license_name, ds.license_uri,
    ds.attribution_text, ds.source_srid, ds.collected_at,
    ds.verified_at, ds.license_reviewed_at
""")
    op.execute("""
GRANT SELECT ON geo_public.source_attributions TO maalenex_geo_public_reader
""")
    op.execute("""
REVOKE ALL ON geo_public.source_attributions FROM PUBLIC
""")
    op.execute("""
GRANT maalenex_geo_public_reader TO CURRENT_USER
WITH INHERIT FALSE, SET TRUE
""")


def downgrade() -> None:
    op.execute("REVOKE maalenex_geo_public_reader FROM CURRENT_USER")
    op.execute("DROP VIEW IF EXISTS geo_public.source_attributions")

    # Restore the pre-expiry public-view definitions from revision 0022.
    op.execute("""
CREATE OR REPLACE VIEW geo_public.locations
WITH (security_barrier = true)
AS
SELECT l.id, l.name, l.location_type, l.geom
FROM geo.locations l
JOIN geo.data_sources ds ON ds.id = l.source_id
JOIN geo.publications p
  ON p.entity_type = 'location'
 AND p.entity_id = l.id
 AND p.source_id = l.source_id
WHERE l.status = 'published'
  AND l.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.terminals
WITH (security_barrier = true)
AS
SELECT t.id, t.location_id, t.name, t.geom
FROM geo.terminals t
JOIN geo.data_sources ds ON ds.id = t.source_id
JOIN geo_public.locations pl ON pl.id = t.location_id
JOIN geo.publications p
  ON p.entity_type = 'terminal'
 AND p.entity_id = t.id
 AND p.source_id = t.source_id
WHERE t.status = 'published'
  AND t.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.routes
WITH (security_barrier = true)
AS
SELECT r.id, r.code, r.origin_location_id, r.destination_location_id, r.geom
FROM geo.routes r
JOIN geo.data_sources ds ON ds.id = r.source_id
JOIN geo_public.locations origin_public ON origin_public.id = r.origin_location_id
JOIN geo_public.locations destination_public ON destination_public.id = r.destination_location_id
JOIN geo.publications p
  ON p.entity_type = 'route'
 AND p.entity_id = r.id
 AND p.source_id = r.source_id
WHERE r.status = 'published'
  AND r.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.route_stops
WITH (security_barrier = true)
AS
SELECT s.id, s.route_id, s.location_id, s.terminal_id, s.sequence_number,
       s.geom, s.boarding_allowed, s.alighting_allowed
FROM geo.route_stops s
JOIN geo.data_sources ds ON ds.id = s.source_id
JOIN geo.publications sp
  ON sp.entity_type = 'route_stop'
 AND sp.entity_id = s.id
 AND sp.source_id = s.source_id
JOIN geo_public.routes pr ON pr.id = s.route_id
JOIN geo_public.locations pl ON pl.id = s.location_id
LEFT JOIN geo_public.terminals pt ON pt.id = s.terminal_id
WHERE (s.terminal_id IS NULL OR pt.id IS NOT NULL)
  AND s.status = 'published'
  AND s.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND sp.status = 'published'
  AND sp.revoked_at IS NULL
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.boundaries
WITH (security_barrier = true)
AS
SELECT b.id, b.code, b.name, b.boundary_type, b.geom
FROM geo.boundaries b
JOIN geo.data_sources ds ON ds.id = b.source_id
JOIN geo.publications p
  ON p.entity_type = 'boundary'
 AND p.entity_id = b.id
 AND p.source_id = b.source_id
WHERE b.status = 'published'
  AND b.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
""")
    op.execute("""
CREATE OR REPLACE VIEW geo_public.roads
WITH (security_barrier = true)
AS
SELECT r.id, r.road_class, r.name, r.geom
FROM geo.roads r
JOIN geo.data_sources ds ON ds.id = r.source_id
JOIN geo.publications p
  ON p.entity_type = 'road'
 AND p.entity_id = r.id
 AND p.source_id = r.source_id
WHERE r.status = 'active'
  AND r.publication_eligible
  AND ds.verification_status = 'verified'
  AND ds.publication_eligible
  AND p.status = 'published'
  AND p.revoked_at IS NULL
""")
