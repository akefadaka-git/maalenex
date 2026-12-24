# C3 — Unified fail-closed deletion decision contract

Status: design baseline; no storage deletion, migration, production DB access, deployment, or merge is authorized by this work.

## Purpose

Replace endpoint-specific eligibility predicates with one deterministic decision contract. Every request, dry-run, approval, scheduled retention deletion, and final storage-deletion boundary must evaluate the same policy against current persisted facts. A prior decision is evidence only; it is never reusable authorization.

## Decision shape

The evaluator returns:
- `allowed`: true only when the ordered blocker list is empty;
- `decision_code`: `deletion_allowed` or the first blocker code;
- `reason_codes`: all applicable blocker codes in canonical precedence order;
- `policy_version`: evaluator contract version (`cargo-deletion-v1`).

No free-text, localized, timestamp-dependent or database-order-dependent reason is used as a machine decision code. Human-readable messages are mapped from stable codes at the API boundary. Unknown, missing, malformed, or unavailable facts map to explicit blockers, never implicit approval.

## Canonical blocker precedence

The evaluator returns every blocker in this exact order. The first code is the primary decision reason; the full ordered tuple is retained for audit and diagnostics.

1. `decision_input_invalid` — a required boolean fact is missing or malformed.\n2. `deletion_disabled` — required deletion kill switch is off.
3. `evidence_missing` — evidence identity cannot be resolved.
4. `evidence_already_deleted` — storage deletion is already recorded.
5. `retention_obligation_unresolved` — an applicable mandatory retention obligation is unknown, incomplete, or has a future deadline.
6. `rights_request_open` — any request is open, unverified, unknown, or not explicitly terminal.
7. `legal_hold_active` — any active legal or regulatory hold exists.
8. `dpo_suspension_active` — any active DPO suspension exists.
9. `classification_incomplete` — current authoritative classification is absent, draft, stale, or incomplete.
10. `sensitive_review_incomplete` — sensitive-data overlay lacks completed independent DPO review.
11. `retention_policy_unapproved` — policy is absent, inactive, suspended, retired, or lacks all required approvals.
12. `retention_not_expired` — the latest mandatory deadline has not elapsed.
13. `copy_inventory_incomplete` — inventory is empty, unknown, unverified, or has an unrecognized state.
14. `secondary_copy_present` — any non-primary copy remains present or has not been reconciled.
15. `primary_copy_unavailable` — no verified present primary object is available for the controlled deletion operation.
16. `request_state_invalid` — request is not in an executable state or required dry-run evidence is absent.
17. `requester_approver_not_distinct` — requester and approver are the same principal.
18. `verifier_approver_not_distinct` — verifier and approver are the same principal.
19. `requester_verifier_not_distinct` — requester and verifier are the same principal.

All applicable reasons are returned, not only the first. A failed data read, timeout, transaction conflict, or evaluator exception is a hard denial and must not be converted to an empty blocker list.

## Evaluation and execution protocol

1. Lock the deletion request and evidence row in one transaction where supported.
2. Load all current retention obligations, rights requests, holds/suspensions, classification and review records, active policy approvals, and copy inventory.
3. Build a complete immutable decision input. Missing required source data is represented as an explicit unknown/incomplete fact.
4. Evaluate using the canonical precedence above and persist the decision plus contract version, primary reason, all reason codes, and fact-version/revision references in the audit event.
5. Request and dry-run stages may record a denied or allowed assessment but cannot delete.
6. At final approval, reload and rebuild the complete input inside the execution transaction. Do not reuse a stored dry-run result or earlier approval decision.
7. Evaluate again immediately before invoking object storage deletion. If any fact changed, any source is unavailable, or the decision is not allowed, abort before the storage call.
8. Keep the database transaction/row locks through the storage call where the backend permits. Where distributed storage cannot participate in the DB transaction, use an idempotent deletion operation and persist an execution intent/outcome so retries cannot bypass a newly raised hold. This concurrency protocol requires explicit adapter-level design and tests before activation.
9. Only after storage confirms deletion may tombstone/certificate records be written and the request/evidence states transition to completed/deleted.

## Final-boundary invariants

- The final decision is recomputed from current facts; stale dry-run/approval snapshots cannot authorize deletion.
- A newly opened rights request, active hold, DPO suspension, changed classification, newly extended retention deadline, deactivated policy, or newly discovered copy prevents deletion.
- No storage delete call occurs on denial, unknown input, failed query, or decision exception.
- An allow decision is not a promise that storage deletion succeeded.
- Audit reason ordering is stable across DB row ordering and repeated evaluation of identical facts.

## Required acceptance tests

- Table-driven test for each blocker and combined blockers in canonical order.
- Unknown/missing facts fail closed.
- Stable primary reason and full reason tuple for identical inputs.
- Boundary time tests for deadline equality and timezone-aware timestamps.
- Re-evaluation after a dry-run: mutate each relevant fact between assessment and execution and assert denial.
- Final route test asserts the current evaluator is called immediately before storage deletion and the storage adapter is untouched on denial.
- Concurrent hold/rights-request insertion test against the production database engine in isolated CI, with transaction/locking behavior documented.
- Idempotent retry tests for storage success followed by DB commit failure and storage timeout/unknown outcome.

## Scope boundary

This C3 slice establishes the contract and pure evaluator/test baseline first. Endpoint integration, transaction/locking semantics, scheduler convergence, and storage adapter idempotency follow as separately inspected implementation steps. Existing migrations and tables are reused; no schema change is presumed.
