# C3 O1/O2 Audit-History Boundary Decision

Status: boundary decision implemented for O1. Authorization A producer contracts are persisted and tested; Authorization B read-only retrieval is implemented in `backend/app/domains/cargo/deletion_audit_history.py`. Exact-SHA PostgreSQL acceptance passed at `8c260071b1de32302232853f298cd7a66f0ac6d2` (run #70 / `51746037882`; 118 passed, Ruff passed). O2 remains separately gated.

## Decision

C3 audit-history collection, normalization, bounded correlation, and integrity/coverage reporting belong in **O1**. O1 is the read-only observability data layer. The authenticated, permission-controlled API that exposes O1 results belongs in **O2**.

Moving audit-history retrieval entirely to O2 would put persistence queries and observability aggregation in the API layer, blur the O1/O2 separation, and make the O0 observability contract depend on an endpoint rather than a reusable read-only data service.

## Repository evidence

- The repository defines the shared `audit_events` table and `AuditEvent` model in `backend/app/domains/audit/models.py`.
- The audit foundation migration creates indexes for `event_type`, `occurred_at`, `actor_id`, `organization_id`, `resource_id`, `request_id`, and `correlation_id`.
- The same migration installs a database trigger that rejects UPDATE and DELETE operations on `audit_events`; the table is append-only at the database boundary.
- `backend/app/domains/audit/service.py` provides `record_event` and recursive metadata redaction. This confirms a shared event-writing mechanism exists; it does **not** prove that every C3 lifecycle, approval, execution, provider-outcome, or reconciliation path emits the required events.
- The current O1 snapshot service reads C3 state tables but does not query `AuditEvent`. It explicitly reports that a separate reconciliation event ledger is unavailable.

## O1 responsibilities — read-only data layer

O1 responsibilities are implemented as follows:

1. Queries only existing `audit_events` rows and the deletion-request/evidence relationship; never calls `record_event` or writes/repairs audit data.
2. Define a reviewed C3 event/resource allowlist. Do not treat every generic audit event as a C3 recovery event.
3. Returns a bounded, deterministic event-history view ordered by `occurred_at` and audit UUID, with a maximum 3,650-day window and a hard 200-event result cap.
4. Correlates canonical deletion-request resource pairs and exact legacy operation keys; unique-evidence legacy links are conservative, while multi-request evidence links are marked ambiguous. `request_id`, timestamp proximity, and actor identity are not used.
5. Exposes only event type, derived action, normalized outcome, allowlisted reason code, occurrence time, bounded actor type/role, correlation status, and an opaque pseudonymous event reference. Raw IDs and all raw metadata are excluded.
6. Preserve the distinction between current-state snapshots and append-only event history. Do not infer a complete history from current state or from an empty event query.
7. Reports producer coverage per event contract. The eight Authorization A event types are verified by PostgreSQL persistence tests. All five legacy event types remain `unverified` because source call sites are not persisted-event proof. Overall history completeness is therefore `incomplete`, and an empty result is not proof that no event occurred.
8. Uses SELECT-only SQL and bounded query behavior. PostgreSQL tests cover read-only statements, time bounds, result caps, canonical/legacy/ambiguous correlation, safe projection, and incomplete producer coverage.

No schema migration, index migration, backfill, or audit mutation was introduced. Any future query-plan-driven index proposal remains separately gated.

## O2 responsibilities — authenticated access layer

O2 may expose the O1 event-history projection through an API only after separate authorization. O2 owns:

- Authentication and explicit permission checks for audit-history access.
- Tenant/organization scoping and cross-tenant access prevention.
- Request validation, bounded pagination/time windows, response serialization, and rate limiting.
- Consistent authorization for both snapshot and event-history data.
- API-level tests proving unauthorized and cross-tenant requests cannot retrieve audit records.

O2 must not reimplement audit-table queries or bypass the O1 data service. O1 itself is an internal data service, not a public endpoint and not an authorization substitute.

## Explicit non-goals and safety boundary

This work does not authorize or introduce recovery workers, retries, lease acquisition/renewal/mutation, automatic reconciliation, automatic manual-review resolution, storage-adapter calls, provider access, state transitions, production database operations, deployment, or merge.

## Acceptance interpretation

- The existing snapshot implementation and its earlier exact-SHA CI validate current-state recovery diagnostics.
- Authorization A producer tests validate the eight new request-scoped event producers.
- The new O1 retrieval service is implemented and dedicated PostgreSQL tests and exact-SHA workflow #70 passed.
- O1 does not claim complete history because the five legacy producer contracts remain unverified or partial.
- O2 remains a later, separately gated API/authorization stage; it is not the place to defer O1's data collection responsibility.
