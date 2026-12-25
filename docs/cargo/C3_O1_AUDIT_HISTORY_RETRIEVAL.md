# C3 O1 Read-Only Audit-History Retrieval

Status: implemented under Authorization B; exact-SHA PostgreSQL acceptance passed. This is an internal O1 data-service capability, not an API endpoint.

## Scope

The service `backend/app/domains/cargo/deletion_audit_history.py` returns a bounded, read-only audit-history projection for one deletion request. It queries the existing append-only `audit_events` table and the existing deletion-request table. It performs SELECT statements only and does not flush, commit, mutate ORM state, call storage adapters, or change recovery state.

No migration, index, backfill, producer change, O2 endpoint, worker, retry, lease mutation, reconciliation action, merge, or deployment is included.

## Query contract

- Core event allowlist is explicit: the five legacy lifecycle event types and the eight Authorization A event types.
- Contextual governance events and wildcard event families are excluded.
- The requested deletion request is loaded by its UUID; the associated evidence ID is used only to locate legacy evidence-scoped events.
- Time window is inclusive, timezone-aware, and capped at 3,650 days.
- Event limit is enforced in SQL, with a hard maximum of 200.
- Source count is computed separately from the bounded result query.
- Ordering is deterministic: `occurred_at ASC, audit event UUID ASC`. The query selects newest bounded candidates in reverse order, then returns the selected projection in ascending order.
- No cursor or pagination API is introduced.

## Correlation contract

1. Exact `resource_type=cargo_delivery_evidence_deletion_request` and `resource_id=<requested deletion request UUID>` is `exact`.
2. Legacy evidence-scoped events with an exact, versioned `cargo-evidence-delete:v1:<UUID>` operation key matching this request are `legacy_exact`.
3. If the evidence has exactly one deletion-request row, an allowlisted legacy evidence-scoped event can be associated as `legacy_exact`.
4. If the evidence has multiple deletion requests and no exact operation key, the event is returned as `ambiguous`, never silently attributed.
5. A valid operation key for another request excludes that event from this request's projection.
6. `AuditEvent.request_id` is never used. Timestamp proximity and actor identity are never correlation mechanisms.

The legacy fallback uses the existing deletion-request/evidence relationship and the exact operation-key format already present in lifecycle source. It does not rewrite or backfill legacy rows.

## Projection and privacy

The service returns only event type, derived allowlisted action, timestamp, bounded actor type, syntax-validated role snapshot, allowlisted outcome, approved reason codes, correlation status, and a 64-bit SHA-256 pseudonymous event reference.

It never returns raw actor, resource, request, or correlation IDs; raw metadata; operation keys; evidence identifiers; object keys; provider request IDs; arbitrary reason text; exception text; credentials; contact data; or presigned URLs.

No `metadata_redacted` object is returned. In particular, metadata nested inside lists is never traversed or projected. A raw user-supplied deletion reason stored in a legacy reason_code is omitted unless it exactly matches the explicit safe reason-code allowlist.

The pseudonymous references are stable, unkeyed hashes, not anonymization. They remain sensitive pseudonymous data.

## Producer coverage

Coverage is reported independently of event-row count:

| Event contract | Coverage |
|---|---|
| `deletion_verified` | verified |
| `deletion_approved` | verified |
| `deletion_execution_started` | verified |
| `deletion_provider_outcome` | verified |
| `deletion_reconciliation_started` | verified |
| `deletion_reconciliation_completed` | verified |
| `deletion_manual_review_entered` | verified |
| `deletion_cancelled` | verified |
| `deletion_requested` | unverified |
| `deletion_decision_denied` | unverified |
| `deletion_intent_prepared` | unverified |
| `deletion_recovery_required` | unverified |
| `deletion_completed` | unverified |

The five legacy event contracts are all `unverified`: source call sites exist, but PostgreSQL tests have not proven their persisted-event behavior. They are not promoted to `partial` or `verified` on source inspection alone. Therefore the current history completeness is `incomplete`, even when all returned rows correlate exactly. A zero-row result never proves that no activity occurred.

## PostgreSQL acceptance tests

The new tests in `backend/tests/test_postgres_cargo_deletion_concurrency.py` verify:

- exact canonical correlation;
- exact legacy operation-key correlation;
- ambiguous evidence-only history when multiple requests exist;
- exclusion of non-allowlisted events;
- omission of raw IDs, arbitrary reason text, and all metadata;
- SELECT-only SQL during retrieval;
- SQL time-window filtering and hard result cap;
- producer coverage remains incomplete where legacy producer persistence is unverified.

Existing C3 snapshot and producer persistence tests remain in the same exact-SHA workflow.

## Authorization boundary

Authorization B is limited to this O1 internal read-only retrieval service and its tests/documentation. O2 authenticated API exposure, tenant/permission enforcement at an API boundary, schema/index changes, legacy producer changes, backfills, and all recovery execution behavior remain outside scope and require separate authorization.


## Exact-SHA acceptance

- Tested SHA: `8c260071b1de32302232853f298cd7a66f0ac6d2`.
- Workflow run #70 / ID `51746037882`: [C3 exact-SHA deletion decision acceptance](https://github.com/akefadaka-git/maalenex/actions/runs/51746037882).
- PostgreSQL migration upgrade/downgrade/re-upgrade: passed.
- JUnit: 118 passed, 0 failures, 0 errors, 0 skipped.
- Ruff: all checks passed.
- Artifact ID: `17832963264`; ZIP SHA-256: `96c62ebd5c3894a0610eb4ce1c17fc69974be5b5cae49921b9161d225c65b836`.
- JUnit XML SHA-256: `c50ddc792a164d41d3f42f2852c38d79cd12dd2931b329e1ef535af4abbc2774`.
