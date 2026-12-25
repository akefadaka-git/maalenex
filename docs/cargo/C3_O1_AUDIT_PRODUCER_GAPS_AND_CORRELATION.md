# C3 O1 Audit Producer-Gap and Correlation Specification

Status: finalized inspection specification; proposed new audit producers require separate explicit authorization. No producer implementation or O1 retrieval implementation is authorized by this document.

Repository baseline: `f9fdd1f652f8acf650b3086976cc101246c005cb`
Related boundary decision: `docs/cargo/C3_O1_O2_AUDIT_HISTORY_BOUNDARY.md`

## 1. Purpose and scope

This specification freezes the observed C3 deletion audit-event inventory, identifies missing lifecycle producers, and defines the correlation contract required for a later O1 read-only event-history service.

It does not implement producers, query audit history, change schemas, add indexes, backfill events, or authorize recovery behavior changes.

The source inspection covers the C3 deletion lifecycle in `backend/app/routers/cargo_evidence_lifecycle.py`, the shared audit service/model, the audit migration, the cleanup job, and the relevant PostgreSQL tests. Source-level presence is not proof of persisted runtime coverage; persistence coverage remains unverified until PostgreSQL tests exercise real `record_event` commits and retrieval.

## 2. Observed event inventory

The C3 deletion-specific event types observed in the lifecycle router are:

| Event type | Observed purpose | Source-level status |
|---|---|---|
| `cargo.delivery_evidence.deletion_requested` | Deletion request submitted | Producer present |
| `cargo.delivery_evidence.deletion_decision_denied` | Deletion decision rejected | Producer present |
| `cargo.delivery_evidence.deletion_intent_prepared` | Initial intent preparation, currently coupled to approval fields | Producer present; semantic coverage partial |
| `cargo.delivery_evidence.deletion_recovery_required` | Safety block or recovery/manual-review path | Producer present; multiple conditions share one generic event |
| `cargo.delivery_evidence.deletion_completed` | Successful finalization | Producer present |

The cleanup job also contains related background audit events, including orphan cleanup, retention deletion blocked, and hold-review-due events. These are not substitutes for request-specific deletion lifecycle history and must be excluded from the core deletion-request event allowlist unless a separately reviewed use case requires them.

Related governance events (holds, DPO review, rights requests, retention classification, evidence access) may be shown as contextual evidence only through a separate allowlist category. They must not be presented as deletion execution or provider outcome events.

## 3. Producer-gap matrix and proposed event contracts

The following event names are proposals, not existing events. They require separate authorization before any code changes.

| Operation | Current evidence | Proposed event type | Required semantic payload |
|---|---|---|---|
| Independent dry-run verification | Verification fields are committed; no dedicated event call observed | `cargo.delivery_evidence.deletion_verified` | Verification result, verifier role/type, policy/copy-reconciliation outcome |
| Approval accepted | Approval fields are persisted as part of intent preparation; no distinct approval event observed | `cargo.delivery_evidence.deletion_approved` | Approval decision, policy version, decision code, approved reason codes |
| Execution attempt starts | Attempt state/count fields exist; no distinct start event observed | `cargo.delivery_evidence.deletion_execution_started` | Attempt sequence, operation correlation token, execution mode |
| Provider result | Final completion and generic recovery events exist; no dedicated provider-result event observed | `cargo.delivery_evidence.deletion_provider_outcome` | Normalized outcome enum, provider operation phase, safe error category |
| Reconciliation starts | Persisted reconciliation timestamp/state exists; no dedicated start event observed | `cargo.delivery_evidence.deletion_reconciliation_started` | Reconciliation sequence and initiating reason category |
| Reconciliation finishes | Persisted state/outcome exists; no dedicated result event observed | `cargo.delivery_evidence.deletion_reconciliation_completed` | Normalized reconciliation result and resulting state category |
| Manual-review entry | Generic recovery-required event appears on several paths | `cargo.delivery_evidence.deletion_manual_review_entered` | Bounded reason code and originating phase |
| Cancellation | State assignments exist without a dedicated cancellation event | `cargo.delivery_evidence.deletion_cancelled` | Cancellation reason code and actor type/role |

### Producer semantics

- Emit an event only after the operation's validation and decision semantics are established; do not emit success for a failed operation.
- Event persistence must be transactionally consistent with the corresponding state transition wherever the operation uses one database transaction.
- If an external provider call and database commit cannot be atomic, record distinct safe phase events around the boundary only after an approved design explains crash/unknown-outcome semantics. Never imply provider success from a local intent update.
- Do not put raw provider request/response bodies, object keys, credentials, presigned URLs, storage request identifiers, or unrestricted exception strings in event metadata.
- Use normalized outcomes and bounded reason/error categories.
- A retry, worker, automatic reconciliation, lease mutation, or state-transition redesign is outside this proposal and remains prohibited absent separate authorization.
- Existing `deletion_recovery_required` events remain valid for the conditions they actually record. They must not be reinterpreted as proof that a provider outcome or reconciliation result occurred.

## 4. Event-type allowlist

### 4.1 Core deletion lifecycle allowlist

The initial O1 allowlist must contain only the following observed types:

- `cargo.delivery_evidence.deletion_requested`
- `cargo.delivery_evidence.deletion_decision_denied`
- `cargo.delivery_evidence.deletion_intent_prepared`
- `cargo.delivery_evidence.deletion_recovery_required`
- `cargo.delivery_evidence.deletion_completed`

Proposed producer types from Section 3 may be added only after their producers are separately authorized, implemented, and covered by PostgreSQL persistence tests.

### 4.2 Contextual governance allowlist

Hold, DPO, rights-request, retention-classification, and evidence-access events must use a separate explicit list and be labeled as contextual governance history. They must not be mixed into core deletion lifecycle counts or imply deletion progress.

### 4.3 Exclusions

Exclude all event types not explicitly reviewed, including generic events that merely share an evidence resource. Do not wildcard-match `cargo.*` or `cargo.delivery_evidence.*`.

## 5. Correlation contract

### 5.1 Canonical identity

A deletion request is the canonical unit of lifecycle history. An evidence record may have more than one deletion request over time; evidence ID alone is therefore not a unique deletion-operation key.

For newly authorized producers, populate the existing audit columns as follows:

- `resource_type = cargo_delivery_evidence_deletion_request`
- `resource_id = <deletion_request_id>`
- `request_id = <deletion_request_id>` where the shared audit model's request_id semantics permit this use; if request_id is reserved for HTTP request identity, do not overload it—use the canonical resource pair and a dedicated deletion correlation ID instead.
- `correlation_id = <opaque per-deletion-operation correlation identifier>`, stable across events for the same deletion operation and distinct across separate deletion requests.
- Keep evidence identity as a supporting relationship in approved metadata or an existing typed relation, not as the sole deletion-request key.

Before implementation, inspect and freeze the exact `AuditEvent.request_id` semantics. The field must not be overloaded if it means an HTTP request ID. The canonical `resource_type/resource_id` pair plus a dedicated `correlation_id` is the fallback contract.

### 5.2 Correlation precedence

O1 must apply these rules in order:

1. Exact canonical deletion-request resource pair (`resource_type` and `resource_id`) from an approved producer.
2. Exact dedicated deletion-operation `correlation_id`, after verifying that it maps to one and only one deletion request.
3. Legacy `request_id` only if repository evidence confirms it contains the deletion request identifier rather than an unrelated HTTP request identifier.
4. Legacy `operation_key` metadata only if its format, uniqueness, parser, and relationship to a deletion request are explicitly verified and tested.
5. Evidence resource ID may identify related evidence context, but cannot alone establish request identity when multiple deletion requests exist.

If multiple requests match, return an ambiguous/unlinked classification. Never choose the nearest timestamp or infer a request from actor identity.

### 5.3 Legacy event handling

Existing lifecycle events currently use `resource_type=cargo_delivery_evidence` and `resource_id=evidence.id` through the `_audit()` wrapper. The wrapper does not currently populate `request_id` or `correlation_id`.

Therefore:
- Existing events may be attached to a deletion request only when a separately verified exact relationship exists.
- Otherwise classify them as evidence-level contextual events, not request-specific lifecycle events.
- If one evidence record has multiple deletion requests and no exact link, classify the event as ambiguous.
- Do not backfill or rewrite append-only audit records.
- Do not claim complete request history based on evidence-level association.

### 5.4 Ordering and duplicate handling

- Primary ordering: `occurred_at ASC`.
- Stable tie-breaker: immutable audit primary key in a fixed direction.
- Preserve timestamp ties; never use timestamp alone as a unique cursor.
- Do not deduplicate distinct append-only events merely because event type, actor, and timestamp match.
- If a later O1 API needs cursor pagination, use the pair (occurred_at, immutable primary key) and enforce the same bounded time window and maximum page size.

## 6. Safe event projection

O1 may return only:

- allowlisted event type;
- normalized action and outcome;
- approved reason code/category;
- occurrence timestamp;
- approved actor type or role snapshot (not actor ID);
- correlation status (`exact`, `legacy_exact`, `evidence_context_only`, `ambiguous`, `uncorrelated`);
- opaque, sensitive correlation token where needed.

Never expose raw actor/resource/request/correlation IDs, evidence identifiers, object keys, storage request IDs, raw metadata, exception messages, credentials, tokens, personal contact data, or presigned URLs.

Do not return all `metadata_redacted` wholesale. Project individual approved fields. Existing recursive redaction must be hardened/tested for nested dictionaries inside lists before any metadata-derived field is considered.

## 7. Producer-coverage reporting

Coverage must be reported per operation/event contract, independently from the number of rows retrieved:

- `verified`: producer exists and a PostgreSQL test confirms committed event persistence with expected fields.
- `partial`: producer exists but only some relevant paths/outcomes are covered.
- `missing`: no producer exists for the required operation.
- `unverified`: source call exists but persisted behavior has not been proven, or semantics remain unclear.

A zero-row result is not evidence of no activity while producer coverage is missing, partial, or unverified. O1 must expose the coverage state and avoid a “complete history” claim unless all required producers are verified.

## 8. Required tests before O1 audit-history acceptance

PostgreSQL-backed tests must prove:

1. Every existing core event type is persisted by its real producer path, not a mocked `_audit` call.
2. Each newly authorized producer persists exactly the expected normalized event contract.
3. Event and lifecycle state commit/rollback behavior is understood and asserted.
4. Query SQL is SELECT-only; no INSERT, UPDATE, DELETE, DDL, flush, commit, storage-adapter call, or state transition occurs during retrieval.
5. Only explicit allowlisted types and resource pairs are returned.
6. Request correlation precedence, ambiguous evidence-only history, missing correlation, and legacy operation-key handling behave as specified.
7. Ordering is deterministic across timestamp ties and pagination boundaries.
8. Time-window and hard result caps are enforced in SQL.
9. Projection excludes raw identifiers and sensitive metadata.
10. Nested-list redaction behavior is tested, including dictionaries nested inside arrays.
11. Coverage status remains incomplete when producers are absent, even when the query returns zero rows.
12. Existing O1 snapshot tests remain green.

## 9. Authorization gates and execution order

The following are separate authorization decisions:

**Authorization A — new audit producers**

Authorize only the specific producer additions from Section 3. This authorization must not imply permission to implement O1 retrieval, schema changes, migrations, indexes, backfills, O2 API work, workers, retries, or recovery behavior changes.

**Authorization B — O1 read-only retrieval**

After producer contracts are approved and the producer coverage matrix is updated, separately authorize the SELECT-only O1 retrieval and projection implementation.

**Authorization C — any schema/index change**

Not requested. Requires independent query-plan evidence and explicit authorization.

After implementation authorization, inspect the workflow inventory, avoid overlapping runs, and run the repository's exact-SHA acceptance workflow once for the final implementation SHA. Inspect PostgreSQL test results, JUnit artifact, static checks, and exact-SHA logs before declaring O1 complete.

## 10. Explicit non-goals

No recovery workers, retries, lease mutation, automatic reconciliation, automatic manual-review resolution, storage-provider calls, new state transitions, production DB operations, deployment, or merge are included.

This document records a specification only. It does not authorize any of those actions or any new audit producer.
