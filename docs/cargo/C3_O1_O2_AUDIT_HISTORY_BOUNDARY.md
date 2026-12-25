# C3 O1/O2 Audit-History Boundary Decision

Status: boundary decision documented; O1 audit-history query and producer-coverage validation remain outstanding. This note does not claim audit history is implemented or accepted.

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

O1 must, in a separately authorized implementation change:

1. Query only existing `audit_events` rows; never call `record_event` or write/repair audit data.
2. Define a reviewed C3 event/resource allowlist. Do not treat every generic audit event as a C3 recovery event.
3. Return a bounded, deterministic event-history view ordered by `occurred_at` and a stable tie-breaker, with explicit time-window and result-limit semantics.
4. Correlate relevant events to persisted deletion request/intent records using existing request/resource/correlation fields where available. Missing correlation must be represented as unavailable, not guessed.
5. Expose only a minimal safe projection: event type, action, outcome, reason code, occurrence time, actor type/role snapshot where approved, and opaque correlation references. Never expose raw actor IDs, resource IDs, request IDs, correlation IDs, object keys, storage request IDs, secrets, or unreviewed metadata.
6. Preserve the distinction between current-state snapshots and append-only event history. Do not infer a complete history from current state or from an empty event query.
7. Report producer coverage as **unverified/incomplete** until tests establish that each required C3 event path records the expected event. An empty result is not proof that no event occurred when producer coverage is unknown.
8. Use SELECT-only SQL and bounded query behavior. Add tests for query read-only behavior, time bounds, ordering, result caps, redaction, correlation, missing correlation, and event-producer coverage before claiming O1 audit-history acceptance.

No new event producer, schema migration, index migration, backfill, or audit mutation is authorized by this boundary decision. If later query-plan evidence demonstrates a required index, propose it separately for review rather than adding it implicitly.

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

- The existing O1 implementation and its passing exact-SHA CI validate the currently implemented read-only recovery snapshot and diagnostics.
- They do **not** validate audit-history retrieval or C3 audit-event producer completeness.
- Therefore O1 is not fully complete against the broader O0 audit-history requirement until the read-only event-history query and its tests are implemented and validated in a separately authorized change.
- O2 remains a later, separately gated API/authorization stage; it is not the place to defer O1's data collection responsibility.
