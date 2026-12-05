"""Least-privilege canonical MITP runtime roles and internal telemetry source.

Revision ID: 0028_mitp_runtime_security
Revises: 0027_notification_outbox
"""
from alembic import op

revision = "0028_mitp_runtime_security"
down_revision = "0027_notification_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
DO $mitp_roles$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maalenex_geo_device_reader') THEN
        CREATE ROLE maalenex_geo_device_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maalenex_geo_telemetry_ingester') THEN
        CREATE ROLE maalenex_geo_telemetry_ingester NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
    END IF;
END;
$mitp_roles$
""")
    op.execute("""
ALTER ROLE maalenex_geo_device_reader
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT
""")
    op.execute("""
ALTER ROLE maalenex_geo_telemetry_ingester
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT
""")

    # Staff device readers can inspect only the tenant selected by
    # app.current_organization_id. They cannot write or read legacy tables.
    op.execute("""
GRANT USAGE ON SCHEMA geo, geo_audit, geo_internal TO maalenex_geo_device_reader
""")
    op.execute("""
GRANT SELECT (
    id, organization_id, device_identifier, status, credential_version,
    last_sequence, last_seen_at, created_at
) ON geo.devices TO maalenex_geo_device_reader
""")
    op.execute("""
GRANT SELECT (
    id, organization_id, device_id, vehicle_id, assigned_at, unassigned_at
) ON geo.device_vehicle_assignments TO maalenex_geo_device_reader
""")
    op.execute("""
GRANT SELECT ON geo.vehicle_positions, geo_internal.vehicle_positions
TO maalenex_geo_device_reader
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION geo.current_organization_id()
TO maalenex_geo_device_reader
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION geo_audit.record_access_event(uuid, text, text)
TO maalenex_geo_device_reader
""")

    # Device management may create the fixed, non-publishable internal
    # operational source, but cannot edit or approve arbitrary provenance.
    op.execute("""
GRANT SELECT, INSERT ON geo.data_sources TO maalenex_geo_tenant_manager
""")

    # The device-ingest role is deliberately narrower than staff management:
    # it can update sequence/heartbeat fields, resolve one active approved
    # vehicle through a narrow definer function, rate-limit, and append positions.
    op.execute("""
GRANT USAGE ON SCHEMA geo TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
GRANT SELECT (
    id, organization_id, device_identifier, credential_ciphertext,
    credential_version, status, last_sequence
) ON geo.devices TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
GRANT SELECT (
    id, organization_id, provider, source_name, publication_eligible
) ON geo.data_sources TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
GRANT UPDATE (last_sequence, last_seen_at)
ON geo.devices TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
GRANT SELECT (organization_id, device_id, received_at)
ON geo.vehicle_positions TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
GRANT INSERT ON geo.vehicle_positions TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
CREATE POLICY p_vehicle_positions_telemetry_synthetic_only
ON geo.vehicle_positions
AS RESTRICTIVE
FOR INSERT
TO maalenex_geo_telemetry_ingester
WITH CHECK (
    organization_id = geo.current_organization_id()
    AND is_synthetic = true
)
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION geo.current_organization_id()
TO maalenex_geo_telemetry_ingester
""")
    op.execute("""
CREATE OR REPLACE FUNCTION geo.resolve_active_device_vehicle(
    p_device_id uuid,
    p_organization_id uuid
)
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, geo, public
AS $active_vehicle$
DECLARE
    resolved_vehicle_id uuid;
BEGIN
    SELECT a.vehicle_id
    INTO resolved_vehicle_id
    FROM geo.device_vehicle_assignments AS a
    JOIN geo.devices AS d
      ON d.id = a.device_id
     AND d.organization_id = a.organization_id
    JOIN public.vehicles AS v
      ON v.id = a.vehicle_id
     AND v.organization_id = a.organization_id
    WHERE p_organization_id = geo.current_organization_id()
      AND a.organization_id = p_organization_id
      AND a.device_id = p_device_id
      AND a.unassigned_at IS NULL
      AND d.status = 'active'
      AND v.status = 'active'
      AND v.review_status = 'approved'
    ORDER BY a.assigned_at DESC
    LIMIT 1
    FOR SHARE OF a, d, v;

    RETURN resolved_vehicle_id;
END;
$active_vehicle$
""")
    op.execute("""
REVOKE ALL ON FUNCTION geo.resolve_active_device_vehicle(uuid, uuid) FROM PUBLIC
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION geo.resolve_active_device_vehicle(uuid, uuid)
TO maalenex_geo_telemetry_ingester
""")

    # A single internal operational source is created per tenant at device
    # registration. It remains unverified and permanently ineligible for
    # public publication unless a separate governance process changes it.
    op.execute("""
CREATE UNIQUE INDEX uq_geo_mitp_runtime_source
ON geo.data_sources(organization_id, provider, source_name)
WHERE provider = 'MaaleNex MITP'
  AND source_name = 'Internal vehicle telemetry (runtime)'
""")

    # Resolve only the tenant and device UUID before switching into the
    # tenant-restricted ingest role. No credential material is returned.
    op.execute("""
CREATE OR REPLACE FUNCTION geo.resolve_device_tenant(p_device_identifier text)
RETURNS TABLE(device_id uuid, organization_id uuid)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, geo
AS $resolve_device$
    SELECT d.id, d.organization_id
    FROM geo.devices AS d
    WHERE d.device_identifier = p_device_identifier
    LIMIT 1
$resolve_device$
""")
    op.execute("""
REVOKE ALL ON FUNCTION geo.resolve_device_tenant(text) FROM PUBLIC
""")
    op.execute("""
GRANT USAGE ON SCHEMA geo TO CURRENT_USER
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION geo.resolve_device_tenant(text) TO CURRENT_USER
""")

    # The application database role must be able to SET LOCAL ROLE to these
    # non-login capabilities. The migration runner is the application role
    # in the supported deployment procedure.
    op.execute("""
GRANT maalenex_geo_internal_reader, maalenex_geo_device_reader,
    maalenex_geo_tenant_manager, maalenex_geo_catalog_manager,
    maalenex_geo_audit_reader, maalenex_geo_telemetry_ingester
TO CURRENT_USER WITH INHERIT FALSE, SET TRUE
""")


def downgrade() -> None:
    op.execute("""
REVOKE maalenex_geo_internal_reader, maalenex_geo_device_reader,
    maalenex_geo_tenant_manager, maalenex_geo_catalog_manager,
    maalenex_geo_audit_reader, maalenex_geo_telemetry_ingester
FROM CURRENT_USER
""")
    op.execute("REVOKE EXECUTE ON FUNCTION geo.resolve_device_tenant(text) FROM CURRENT_USER")
    op.execute("REVOKE USAGE ON SCHEMA geo FROM CURRENT_USER")
    op.execute("""
REVOKE EXECUTE ON FUNCTION geo.resolve_active_device_vehicle(uuid, uuid)
FROM maalenex_geo_telemetry_ingester
""")
        op.execute("DROP FUNCTION IF EXISTS geo.resolve_active_device_vehicle(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS geo.resolve_device_tenant(text)")
    op.execute("DROP POLICY IF EXISTS p_vehicle_positions_telemetry_synthetic_only ON geo.vehicle_positions")
    op.execute("DROP INDEX IF EXISTS geo.uq_geo_mitp_runtime_source")
    op.execute("""
REVOKE INSERT ON geo.vehicle_positions FROM maalenex_geo_telemetry_ingester
""")
    op.execute("""
REVOKE SELECT (organization_id, device_id, received_at)
ON geo.vehicle_positions FROM maalenex_geo_telemetry_ingester
""")
    op.execute("""
REVOKE UPDATE (last_sequence, last_seen_at) ON geo.devices FROM maalenex_geo_telemetry_ingester
""")
    op.execute("""
REVOKE SELECT (
    id, organization_id, device_identifier, credential_ciphertext,
    credential_version, status, last_sequence
) ON geo.devices FROM maalenex_geo_telemetry_ingester
""")
    op.execute("""
REVOKE SELECT (
    id, organization_id, provider, source_name, publication_eligible
) ON geo.data_sources FROM maalenex_geo_telemetry_ingester
""")
    op.execute("""
REVOKE EXECUTE ON FUNCTION geo.current_organization_id()
FROM maalenex_geo_telemetry_ingester, maalenex_geo_device_reader
""")
    op.execute("""
REVOKE SELECT (
    id, organization_id, device_identifier, status, credential_version,
    last_sequence, last_seen_at, created_at
) ON geo.devices FROM maalenex_geo_device_reader
""")
    op.execute("""
REVOKE SELECT (
    id, organization_id, device_id, vehicle_id, assigned_at, unassigned_at
) ON geo.device_vehicle_assignments FROM maalenex_geo_device_reader
""")
    op.execute("""
REVOKE SELECT ON geo.vehicle_positions, geo_internal.vehicle_positions
FROM maalenex_geo_device_reader
""")
    op.execute("""
REVOKE EXECUTE ON FUNCTION geo_audit.record_access_event(uuid, text, text)
FROM maalenex_geo_device_reader
""")
    op.execute("""
REVOKE USAGE ON SCHEMA geo, geo_audit, geo_internal FROM maalenex_geo_device_reader
""")
    op.execute("REVOKE SELECT, INSERT ON geo.data_sources FROM maalenex_geo_tenant_manager")
    op.execute("REVOKE USAGE ON SCHEMA geo FROM maalenex_geo_telemetry_ingester")
    op.execute("DROP ROLE IF EXISTS maalenex_geo_telemetry_ingester")
    op.execute("DROP ROLE IF EXISTS maalenex_geo_device_reader")
