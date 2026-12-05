# MITP runtime integration

## Scope

The A3.3 runtime uses the canonical SQL-first `geo` schema. New device registrations,
assignments and position events do not write to legacy `public.tracking_devices`,
`public.vehicle_device_assignments` or `public.vehicle_telemetry` tables. Those
tables remain migration/backfill sources only.

The current implementation is synthetic-only. Device identifiers must use the
`SIM-` prefix and each telemetry payload must set `synthetic: true`. This is not
approval to connect real vehicle hardware or publish live positions.

## Staff API

All staff routes require an authenticated staff session, CSRF validation for
mutations, an explicit `organization_id`, active organization membership (or an
explicit platform grant), and the corresponding permission.

| Method | Route | Permission | Purpose |
|---|---|---|---|
| GET | `/api/v1/tracking/devices` | `platform.tracking.read` | Tenant-scoped device registry |
| POST | `/api/v1/tracking/devices` | `platform.tracking.manage` | Register a pending synthetic device; credential shown once |
| POST | `/api/v1/tracking/devices/{id}/assignments` | `platform.tracking.manage` | Assign to an approved, active vehicle |
| POST | `/api/v1/tracking/devices/{id}/assignments/end` | `platform.tracking.manage` | End the active assignment |
| POST | `/api/v1/tracking/devices/{id}/credentials/rotate` | `platform.tracking.manage` | Rotate the device credential; new credential shown once |
| POST | `/api/v1/tracking/devices/{id}/status` | `platform.tracking.manage` | Suspend or revoke a device |
| GET | `/api/v1/tracking/vehicles/{vehicle_id}/latest` | `platform.tracking.read` | Read the latest tenant-scoped position |

One-time credential responses use `Cache-Control: no-store`. Raw credentials are
never persisted; only Fernet-encrypted ciphertext is stored in `geo.devices`.

## Device ingestion

`POST /api/v1/tracking/telemetry` accepts a JSON body up to 4096 bytes and requires:

- `X-MITP-Device-ID`: registered `SIM-` identifier
- `X-MITP-Timestamp`: Unix timestamp in seconds, within five minutes
- `X-MITP-Signature`: HMAC-SHA256 over `timestamp + newline + exact request bytes`

The service enforces active device status, signature verification, monotonic
sequence numbers, an active tenant-matched vehicle assignment, a 120-event/minute
per-device limit, bounded coordinates and motion values, and a 24-hour recorded
timestamp window. Replayed, stale, invalid, unassigned and over-limit events fail
closed.

## Database controls

Migration `0028_mitp_runtime_security` adds:

- `maalenex_geo_device_reader`: read-only tenant-scoped registry and position access
- `maalenex_geo_telemetry_ingester`: column-limited device heartbeat/sequence update
  and append-only position insertion
- A restrictive RLS policy that permits the telemetry role to insert only
  `is_synthetic = true` positions
- A SECURITY DEFINER tenant resolver that returns only device and organization UUIDs
- A unique internal telemetry source per tenant

The telemetry role cannot update or delete positions, change device status, read
legacy tracking tables, or read credential columns beyond the ciphertext needed
for signature verification. Device-reader access excludes credential ciphertext.

PostgreSQL 16 or newer is required for explicit SET-only role memberships. Run
Alembic migrations using the same database role used by the API service so
migration 0028 grants that role the required non-login capability memberships
without inheriting their privileges outside an explicit SET LOCAL ROLE.

## Provenance and publication boundary

Runtime positions reference an internal source record with
`verification_status = unverified` and `publication_eligible = false`. They
must not appear in public GIS views, public map tiles, IROKA evidence, or public
exports. Any future public use requires a separate source/licensing and publication
approval path.

## Configuration

Set `MITP_DEVICE_ENCRYPTION_KEY` to a generated Fernet key only in the server
environment. Keep it stable; changing it requires re-encrypting or re-registering
all devices. If the key is absent or invalid, registration, rotation and ingestion
remain disabled. Never commit the key or include it in logs.

Set `SECURE_COOKIES=true` only when external traffic terminates at a trusted HTTPS
proxy before reaching the ASGI server. The Android client itself requires an HTTPS
API origin.
