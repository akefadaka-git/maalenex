# C3 O2 Authenticated Recovery Observability API

Status: O2 implementation branch. O1 remains the accepted read-only data-layer baseline.

## API surface

- `GET /api/v1/cargo/recovery/organizations/{organization_id}/snapshot?finding_limit=100`
- `GET /api/v1/cargo/recovery/organizations/{organization_id}/deletion-requests/{request_id}/history?window_days=3650&max_events=100`

Both routes require an authenticated staff session and the explicit organization-scoped permission `cargo.recovery.read`.

## Authorization contract

A request is allowed only when all of the following are true:

1. The staff user is active.
2. The target organization is approved.
3. The staff user has an active membership in that organization.
4. The staff user has a non-revoked role assignment for that same organization.
5. The assigned role grants `cargo.recovery.read`.

The permission migration registers the permission only. It does not grant it to any role or user. An administrator must explicitly attach it to a reviewed role and assign that role within the intended organization.

Cross-tenant deletion-request identifiers are indistinguishable from missing identifiers and return 404. Snapshot and history services apply organization filtering before aggregating or returning data.

## Read-only behavior

The API invokes only the O1 SELECT-only services. Its authentication dependency validates the existing session without refreshing `last_seen_at`. A separate PostgreSQL rate-limit counter is updated atomically; no recovery records or audit events are written, no storage adapters are called, and no recovery state is advanced.

## Bounds and data handling

- Snapshot findings: 1–500.
- Audit history: 1–200 events.
- Audit history window: 1–3,650 days.
- Rate limit: 60 requests per minute per authenticated user, organization, and endpoint; excess requests return 429 with `Retry-After`.
- O1 safe projection, conservative correlation, pseudonymous-reference warning, and producer-coverage limitations remain unchanged.
- No raw identifiers or raw event metadata are exposed.

## Explicit exclusions

No recovery workers, retries, lease operations, state transitions, provider/storage calls, automatic reconciliation, production database operations, merge, or deployment are included. The only schema addition is the dedicated API rate-limit bucket table; no recovery or audit schema is changed.
