# MN-014 — Canonical Cargo Evidence, Retention and Rights Architecture

**Artifact:** MN-014-CARGO-CANONICAL-RETENTION-ARCHITECTURE-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** A2 DESIGN SPECIFICATION — OWNER/LEGAL/DPO APPROVALS AND A3 IMPLEMENTATION NOT AUTHORIZED  
**Repository:** `akefadaka-git/maalenex`  
**Baseline:** `main` at `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`  
**Controlling decisions:** MN-005 D1=C, D2=A, D3=C, D5=A; MN-010; MN-013  
**Method:** Design-only reconciliation of existing branch and documentary evidence. No application source, migration, model, database, object store, scheduler or production record was changed or accessed.

## 1. Decision and scope

This specification defines one replacement Cargo evidence lifecycle contract. It supersedes neither PR #50 nor PR #51 as historical evidence. Both remain preserved and neither may be merged unchanged.

The replacement is a normalized, multi-axis lifecycle model. It does not encode legal classification, personal-data characteristics, retention disposition, legal hold, rights-request state and deletion execution in one mutually exclusive status or a set of ambiguous boolean flags.

This is an A2 architecture specification. It does not select a statutory retention period, make a legal determination, approve a DPO conclusion, authorize deletion, create an Alembic revision, or authorize A3/A5.

## 2. Design principles

1. **Purpose and provenance first:** every evidence object has a recorded purpose, origin, controller/processor context, owning tenant and authoritative lifecycle events.
2. **Multi-axis classification:** one item may simultaneously be accounting evidence, commercial correspondence and personal data. Classification dimensions are composable, not mutually exclusive.
3. **Fail closed:** missing classification, trigger date, policy approval, authority, legal-hold state or rights review blocks destructive action.
4. **Separate duties:** classification, Legal determinations, DPO review, deletion authorization, execution and verification are distinct attributable actions.
5. **No invented law:** periods and triggers are sourced to approved legal/professional determinations and remain inactive until approved.
6. **Append-only accountability:** material transitions and decisions produce immutable audit events; corrections are superseding events, not silent rewrites.
7. **Storage-independent semantics:** database rows, primary objects, replicas, backups, exports and restored copies share one deletion/hold policy contract.
8. **Privacy by minimization:** metadata and tombstones contain only fields demonstrably necessary for their approved purpose.
9. **No hidden automation:** dry-run, eligibility evaluation, authorization, execution and verification are separate phases.
10. **Tenant isolation:** every record, object reference, event, policy scope and access decision is tenant-scoped and authorization-checked.

## 3. Canonical bounded context and entities

The canonical contract is expressed as the following logical entities. Names are conceptual identifiers, not committed ORM class names.

| Entity | Responsibility | Key constraints |
|---|---|---|
| EvidenceObject | Identity and metadata for a Cargo evidence item | Stable ID; tenant; object key reference; checksum; media type; size; created/received timestamps; source and purpose |
| EvidenceClassification | Versioned classification assertions | Multiple legal/purpose categories and personal-data overlays; source; actor; confidence/review state |
| RetentionPolicy | Versioned, scoped retention rule | Source citation; category; trigger definition; duration; effective interval; approval state; policy hash |
| RetentionAssessment | Evaluation of one evidence item against applicable policies | Input policy versions; trigger facts; calculated earliest/latest bounds; unresolved conflicts; evaluator version |
| LegalHold | Independent hold instruction and lifecycle | Authority; scope; reason; effective time; issuer; review date; release authority and evidence |
| RightsRequest | Data-subject request and item-level disposition | Request reference; identity-verification state; right invoked; scope; deadline source; decision; response evidence |
| DeletionCase | Controlled proposal and authorization to delete | Eligibility snapshot; blockers; approvers; dry-run; execution batch; result; verification |
| StorageReplica | Inventory of primary, replica, backup and export copies | Region/provider; object/version reference; retention/restore class; last inventory time |
| AuditEvent | Append-only evidence of access and lifecycle decisions | Actor, action, target, tenant, timestamp, reason, correlation ID, before/after digest |
| EvidenceTombstone | Minimal proof that a controlled deletion occurred | Non-content identifier/digest, deletion event, policy version, authorization and verification references |
| DestructionCertificate | Evidence of completed destruction across defined storage scope | Scope, method, result, exceptions, approvers, verification; retention separately undetermined until approved |

The model must not duplicate binary content into the relational database. Object storage keys and checksums are references and integrity controls, not public URLs. Secrets, signed URLs and credentials must never be persisted in audit payloads.

## 4. Multi-axis classification contract

Each evidence item supports independent classification dimensions:

- **Purpose:** delivery proof, dispatch/consignment operations, customer support, dispute resolution, accounting, tax, commercial correspondence, security/fraud investigation, or another explicitly approved purpose.
- **Legal/record category:** category identifiers governed by an approved policy catalogue. A category may be absent or pending; absence is not interpreted as non-regulated.
- **Personal-data overlay:** none verified, personal data, special/sensitive category where legally defined, identity document, image/face, signature, location, contact detail, financial identifier, or other approved descriptor. These are data-characteristic flags, not legal conclusions.
- **Confidentiality/access class:** public, internal, confidential, restricted, with finer-grained permissions enforced independently.
- **Source and provenance:** uploader/system, originating workflow, collection notice/version, lawful-basis register reference, timestamp and classification evidence.
- **Review state:** unclassified, proposed, reviewed, disputed, approved, superseded. A destructive operation requires approved classification.

Multiple values may coexist. Reclassification creates a new version with actor, reason, evidence and timestamp. A previous classification is retained as history, not overwritten.

## 5. Retention policy and assessment semantics

A policy version must include:

- immutable policy identifier and version;
- evidence category and scope;
- purpose and applicable tenant/controller context;
- source instrument, provision or attributed professional determination;
- trigger event and authoritative source field;
- duration and calculation convention, including calendar/time-zone semantics;
- effective-from/effective-to interval;
- Legal reviewer and decision reference;
- DPO review or documented non-applicability determination where required;
- Owner approval reference;
- policy hash and publication state.

Policy states: DRAFT → REVIEW_REQUIRED → APPROVED → ACTIVE → SUPERSEDED or WITHDRAWN. Only an approved, explicitly activated version may participate in production eligibility. No A2 artifact activates a policy.

For an item matching multiple valid obligations, the assessment must retain every matched policy and trigger. The system must not silently collapse distinct legal obligations into one flag. The applicable destruction date is calculated using a documented conflict-resolution rule approved by Legal; where obligations conflict or source evidence is incomplete, the assessment is BLOCKED_PENDING_REVIEW rather than guessing.

The following values remain explicitly **NOT APPROVED / NOT DETERMINED** unless supported by a new attributed decision:
- category-specific retention durations and trigger dates;
- residual operational retention duration;
- destruction-certificate retention;
- universal audit-log or tombstone retention periods;
- backup expiry and restore/replay treatment;
- any claim that a professional recommendation is a universally applicable statutory period.

MN-010 records a professional determination of 10 years for Cargo-evidence tombstones from deletion and a recommendation of 5 years for audit entries from creation. Those are not a final Owner-approved schedule and must not be hardcoded as universal legal rules.

## 6. Legal holds

A legal hold is independent of retention assessment and rights-request processing.

A hold record requires:
- unique hold reference and issuing authority;
- documented legal matter and scope;
- evidence/tenant/person/period selectors;
- reason and supporting authority reference;
- issuer identity and authorization;
- effective timestamp and review date;
- periodic review outcome;
- release authority, written release evidence and release timestamp.

Hold issuance and release are separate privileged actions. The DPO may review privacy implications but does not silently substitute for the Legal/Compliance authority responsible for issuing or releasing a hold. A hold suspends destructive eligibility for its covered scope. A rights request cannot automatically release a hold. A hold may cover primary, replica, backup, export and restored copies as specified by its approved scope.

## 7. Rights-request workflow

Rights requests are case-managed independently from deletion execution:

1. Receive request and create immutable request reference.
2. Verify identity proportionately; record verification outcome, not unnecessary identity artifacts.
3. Determine applicable right, scope, controller and deadline from approved SOP/legal source.
4. Locate relevant records using permission-controlled search.
5. Record item-level exceptions: legal hold, mandatory retention, third-party rights, unresolved classification, security or other attributed grounds.
6. Obtain Legal/DPO review where required.
7. Record decision, response content/version, delivery evidence and closure.
8. If erasure is approved, create a separate DeletionCase; the request itself never triggers a purge.

Request states: RECEIVED, IDENTITY_REVIEW, SCOPE_REVIEW, LEGAL_DPO_REVIEW, DECIDED, RESPONSE_PENDING, RESPONDED, CLOSED, REJECTED_WITH_REASON, WITHDRAWN. State transitions require actor, timestamp, reason and evidence reference.

The deadline and response obligations are not hardcoded in this A2 specification; they must be sourced from the approved jurisdiction-specific SOP and legal determination.

## 8. Deletion eligibility and controlled execution

One shared eligibility evaluator must gate every destructive path: user-initiated deletion, administrator action, scheduled purge, orphan cleanup, storage lifecycle rule, replica cleanup and restore reconciliation.

A case is ineligible if any of the following is true:
- classification is absent, disputed or unapproved;
- a required trigger date or authoritative source is missing;
- no active, approved policy applies;
- Legal/DPO/Owner approval required by policy is missing;
- an active legal hold covers the item;
- a rights request or investigation is pending and has not been dispositioned;
- the policy match is ambiguous or conflicting;
- storage/replica inventory is incomplete;
- tenant ownership or object identity cannot be verified;
- a backup/restore exception is unresolved;
- kill switch is active or execution authorization has expired.

Required phases:
A. **Eligibility evaluation** — deterministic, read-only, versioned output.
B. **Dry-run** — lists exact candidate IDs, blockers, policy versions, copy inventory and projected actions; no mutation.
C. **Authorization** — separate approver(s), dual control for high-impact batches, scoped and expiring authorization.
D. **Execution** — idempotent batch with bounded rate, retries, checkpoints and kill switch.
E. **Verification** — independently reconcile primary, replicas, caches, exports and backup lifecycle; record residual exceptions.
F. **Closure** — issue minimized tombstone/certificate only after verification.

The same policy engine and authorization contract must be used by manual, scheduled and orphan-cleanup pathways. No privileged endpoint may bypass it.

## 9. Backup, replica and restore semantics

The system must maintain a discoverable copy inventory, including primary objects, versioned objects, replicas, caches, exports, backups and disaster-recovery copies. Actual provider, region and lifecycle facts are currently not verified; no storage provider is assumed.

The approved policy must specify whether deletion is immediate, queued to backup expiry, cryptographic erasure, or another documented method for each copy class. A backup restore must replay deletion/hold/tombstone controls before restored data becomes available to users or downstream jobs. A restored object subject to a hold must remain preserved but access-restricted according to the hold. An object marked for deletion must not re-enter service after restore.

If a copy cannot be individually deleted, record its location, isolation, expiry mechanism, access restriction, expected expiry and verification evidence. Do not claim complete erasure while a known copy remains.

## 10. Audit, tombstone and destruction certificate

Audit events are append-only and tamper-evident. Record access, classification, policy publication, hold issue/release, rights decisions, deletion eligibility, approvals, execution, failure, retry, verification and restoration events.

Audit payloads must avoid evidence content and unnecessary personal data. Access to audit records is separately permissioned. Retention of audit events, tombstones and destruction certificates is governed by separate approved policy classes; one class must not inherit another's duration by default.

Tombstones must be minimized and must not become a shadow archive of deleted content. The exact identifier/digest fields and their retention remain subject to a privacy/legal assessment.

## 11. Security, authorization and operational safeguards

- Tenant-scoped RBAC and object-level authorization on every read/write.
- Least privilege and time-bounded elevated access.
- Separate roles/permissions for classification, Legal hold, DPO review, deletion approval, execution and verification.
- No self-approval for a consequential action; dual control for batch or irreversible actions.
- Signed/short-lived access to private evidence; no public object URLs.
- Encryption in transit and at rest, managed key rotation and access logging; key custody and provider details require separate verification.
- Malware/type/size validation and checksum verification on upload/download.
- Rate limiting, abuse controls, anomaly detection and incident response linkage.
- Idempotency keys, transactional outbox for asynchronous state transitions, retry limits and dead-letter handling.
- Global kill switch, per-tenant disablement and safe read-only mode.
- Synthetic test fixtures only until data, privacy and operational gates are separately approved.

## 12. Canonical API and state-transition contract

API operations are conceptual until A3:
- create evidence metadata and private object upload session;
- classify/reclassify evidence;
- request/record retention assessment;
- create/review/release legal hold;
- create and progress rights request;
- run deletion eligibility and dry-run;
- authorize/execute a deletion batch;
- verify copy disposition and close a deletion case;
- inspect audit/tombstone/certificate with restricted permissions.

All mutating operations require authenticated actor, tenant, correlation/idempotency reference, expected version or ETag, reason and auditable outcome. State transitions use optimistic concurrency; stale updates are rejected rather than silently overwriting concurrent decisions.

## 13. D01–D14 traceability

| D | Required control in replacement | Current evidence status / gate |
|---|---|---|
| D01 licensing/registration | Operator/controller role and service scope metadata; external legal determination | UNRESOLVED; no legal conclusion |
| D02 DPO | Attributed threshold assessment and appointment/registration workflow if triggered | UNRESOLVED |
| D03 DPIA | Versioned data-flow/risk assessment and approval linkage | PARTIAL |
| D04 inventory/flows | Field-level inventory, upload sources, processors and copy map | PARTIAL; runtime/file contents not verified |
| D05 hosting/residency | Region/provider/copy inventory and access provenance | UNRESOLVED |
| D06 international transfers | Destination/access map and safeguards/approval linkage | UNRESOLVED |
| D07 notices/lawful basis/retention | Notice version, purpose, basis and approved policy references | UNRESOLVED |
| D08 processors | Processor/subprocessor registry and executed agreement references | UNRESOLVED |
| D09 rights | Case workflow, identity verification, decision and response evidence | PARTIAL — software only |
| D10 security | Access, encryption, key, backup, incident and assurance evidence | PARTIAL — engineering only |
| D11 audit/tombstone | Independent minimized record classes and approved schedules | PARTIAL |
| D12 holds | Independent issue/review/release authority and evidence | PARTIAL |
| D13 Legal/DPO | Separate attributed determinations and Owner acceptance | PARTIAL |
| D14 accounting/tax/commercial | Multi-class retention match and approved source triggers | PARTIAL |

No D01–D14 status is upgraded by this specification. “Not recovered” remains distinct from “does not exist.”

## 14. Migration and ORM implementation requirements (A3 input only)

The future implementation must:
- preserve existing accepted migration history and assign unique new revision identifiers only after exact parent graph freeze;
- use additive, staged migrations where populated data may exist;
- define backfill provenance, nullability transition, uniqueness, indexes and rollback limitations;
- avoid destructive column/table drops in the same release as new classification logic;
- make all new foreign keys tenant-safe and index query/authorization paths;
- use database constraints for invariants that can be expressed safely;
- make ORM relationships and API schemas derive from one canonical field vocabulary;
- include migration-to-model coverage and metadata registry checks;
- test fresh install, upgrade from each supported predecessor, downgrade where safe, re-upgrade, populated-data backfill and concurrent state transitions;
- never claim downgrade safety for irreversible deletion or data transformations without explicit evidence.

The implementation must reconcile and supersede the incompatible fields and rights-request contracts from PR #50/#51. It must not simply copy one alternative's schema and relabel it as replacement.

## 15. Acceptance criteria before A2 closure / A3

A2 design acceptance:
- one normalized domain contract and state machine;
- classification axes and policy conflict semantics documented;
- D01–D14 traceability and explicit unresolved legal facts;
- rights, holds, deletion, backup/restore and audit responsibilities separated;
- PR #50/#51 historical disposition explicit;
- migration and ORM requirements complete;
- no invented legal period or approval.

A3 implementation acceptance (not authorized here):
- unique revision graph and reviewed populated-data plan;
- exact-SHA migration/model/API tests;
- tenant isolation and RBAC tests;
- concurrency/idempotency and bypass-resistance tests;
- synthetic end-to-end evidence lifecycle;
- dry-run/kill-switch/restore tests;
- independent security review at the pre-deployment gate;
- separate Legal/DPO/Owner approval before policy activation or production data use.

## 16. Final disposition

- MN-014: DESIGN SPECIFICATION DELIVERED when committed; approval remains pending.
- PR #50 and #51: PRESERVED AS COMPETING HISTORICAL EVIDENCE; neither selected or merged.
- Cargo legal/privacy closure: PARTIAL / NOT CLOSED.
- Retention activation, scheduled deletion and production purge: DISABLED / NOT AUTHORIZED.
- A3 implementation, migration execution, merge and A5 deployment: NOT AUTHORIZED by this record.
