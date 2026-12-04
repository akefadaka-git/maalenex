# MaaleNex Implementation Roadmap

**Document ID:** MN-ROADMAP-001  
**Version:** 1.0  
**Status:** Owner-requested execution roadmap; planning baseline, not a release approval  
**Repository:** `akefadaka-git/maalenex`  
**Default branch:** `main`  
**Baseline observed before this document commit:** `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78` (2026-11-25)

## 1. Purpose and governing principles

This roadmap sequences MaaleNex into a coherent mobility, transport, logistics and commerce platform while preserving the approved architecture, existing work and stage gates.

The roadmap is subordinate to approved specifications and Owner decisions. It does not approve a new product scope, unfreeze A1, select a competing Cargo implementation, authorize a PR merge, enable a provider, activate real-money transactions, migrate production data or deploy.

Principles:

1. **MaaleNex is the system of record and execution authority.** IROKA is a separate advisory intelligence layer. It must remain disabled by default, fail closed, and must not execute business mutations or transactions.
2. **Preserve the approved baseline.** Frozen Platform A1 v1.1 remains authoritative. A1 v1.2 is a proposal only and is not approved or frozen.
3. **Use evidence, not assumptions.** Every implementation and acceptance claim must identify the exact commit SHA, workflow run/job, test result and artifact where applicable.
4. **Keep stage gates separate.** A1 specification/freeze → A2 read-only reconciliation → A3 implementation → A4 exact-SHA verification → independent review immediately before deployment where required → separately authorized A5 deployment.
5. **No production side effects during planning or verification.** No production migration, data mutation, provider activation, retention activation/deletion, paid-service activation or deployment without the applicable separate authorization.
6. **Prefer existing branches and work.** Reconcile current candidate branches before creating new ones. Do not merge a PR as part of verification. The sequence is fix → test → exact-SHA verification → explicit merge authorization → merge → post-merge verification.
7. **Cargo legal/privacy controls are hard gates.** Cargo D01–D14 Legal/DPO/Owner evidence remains open and mandatory before Cargo retention activation, deletion or purge. Neither competing PR #50 nor PR #51 is selected unchanged.

## 2. Target platform structure

### 2.1 Shared platform foundation

Build and verify a common foundation before expanding domain behavior:

- Identity, authentication, authorization and role/capability enforcement.
- Tenant and organization boundaries.
- Canonical API contracts and backend runtime.
- Database ownership, SQLAlchemy model registry and a single coherent Alembic migration graph.
- Audit/event records, configuration and secret handling.
- Notifications and operational administration.
- Common observability, error handling, rate limiting and operational controls.

### 2.2 Business domains

| Domain | Scope | Dependency / release order |
|---|---|---|
| Passenger | Passenger web/Android experience, identity, trip discovery, booking/reservation and operator workflows | First customer-facing release; depends on shared foundation |
| Mobility / MITP / GIS | Biker and vehicle operations, synthetic-to-authorized telemetry path, maps, routes, stops and location evidence | After foundation; passenger map integration must use the canonical GIS contract |
| Intercity transport | Route, stop, schedule, operator and seat inventory workflows | Passenger foundation, then verified route/stop provenance |
| Cargo / logistics | Cargo lifecycle, dispatch, custody/evidence, delivery and retention governance | After shared identity, audit and lifecycle foundations; legal/privacy gates apply |
| Finance / payments | Ledger, fares, commissions, reconciliation and payment-provider abstraction | Core foundation first; real-money activation separately gated |
| Commerce | Merchant/distributor catalogues, orders and commercial workflows | After identity, notifications and finance controls |
| Platform services | Notifications, admin, reporting, support and analytics | Shared capabilities delivered incrementally across releases |

### 2.3 IROKA boundary

IROKA may provide advisory analysis from permission-filtered, provenance-complete, approved data. The integration must be read-only, disabled by default, fail closed on missing/expired/unauthorized evidence, and preserve immutable request/decision binding. It must not receive private coordinates or invoke MaaleNex mutations, payments, booking, dispatch or retention actions.

## 3. Stage-gated execution plan

### A1 — Assessment, specification and freeze

**Status:** Frozen Platform A1 v1.1 is the governing baseline.  
**Rule:** Do not silently change scope. Any proposed v1.2 change requires a separately recorded Owner decision and explicit freeze.

Maintain:
- approved product/domain boundaries;
- role, authority and tenant model;
- data classification and legal/privacy constraints;
- external dependencies and licensing assumptions;
- acceptance criteria for each release.

### A2 — Read-only reconciliation

**Governance status:** MN-series A2 is recorded as **CLOSED — Owner-approved with explicit deferred conditions** in the MN-020 decision package described by PR #61. This closure does not mean every technical integration has passed verification.

**First execution priority:** establish a current, reproducible technical baseline without changing source, migrations, workflows, databases, secrets or production services.

Required outputs:
1. Exact current `main` SHA and branch/PR ancestry map.
2. Reconciled PR state using actual Git refs and merge commits, not non-null metadata fields alone.
3. Complete Alembic revision graph, including all candidate branches, duplicate revision IDs, multiple heads and parent relationships.
4. Canonical model-registry inventory and ownership map, including SQL-first exceptions.
5. Passenger/MITP/GIS API, map, telemetry, provenance, licensing and tenant-enforcement integration matrix.
6. Cargo branch comparison and a non-destructive resolution plan for competing alternatives.
7. Passenger web/Android API-origin, CORS, cookies/CSRF, emulator and physical-device evidence matrix.
8. Security, privacy, legal, operational and release blocker register.
9. Prioritized A3 backlog with dependencies and exact evidence references.

A2 reconciliation is read-only. It does not execute migrations, merge/rebase/cherry-pick branches, dispatch workflows, change secrets or activate providers.

### A3 — Implementation

Implement in dependency order, using existing candidate branches where viable.

| Work package | Deliverables | Exit condition |
|---|---|---|
| A3.1 Core foundation | Identity/auth, RBAC/tenant enforcement, API contracts, model registry, consolidated migration ancestry, audit/configuration | Clean-install and migration graph are deterministic; authorization tests pass |
| A3.2 Passenger MVP | Web/Android integration, passenger/operator journeys, trip/seat/booking flows, support and operational interfaces | Exact-SHA backend/frontend/Android acceptance; externally hosted non-production API journey and physical-device checks scheduled before release |
| A3.3 Mobility and GIS | Canonical PostGIS data, map runtime, route/stop provenance, MITP telemetry and staff-only tracking | Single migration head; tenant controls, licensing/provenance and publication/revocation gates verified |
| A3.4 Cargo/logistics | Cargo lifecycle and evidence controls, custody/dispatch/delivery, legal/privacy interlocks | One selected implementation; D01–D14 evidence and Legal/DPO decisions closed before retention activation/deletion/purge |
| A3.5 Finance/payments | Ledger, fares, commissions, reconciliation and provider abstraction | Accounting invariants and reconciliation tests pass; live payments remain disabled pending separate approval |
| A3.6 Platform services | Notifications, admin/reporting, commerce integration and IROKA advisory | Domain-specific authorization, audit, reliability and fail-closed tests pass |

No package may bypass its dependencies. A candidate branch's tests do not prove the integrated `main` graph.

### A4 — Exact-SHA verification

A4 is performed separately for each release candidate and must identify the exact commit tested.

Minimum verification matrix:
- Backend unit/integration tests, lint/type checks and production build.
- Frontend tests and production asset build.
- Android build, unit tests, emulator smoke and physical-device acceptance.
- Empty-database migration upgrade, metadata parity, downgrade/re-upgrade where safe, and single-head assertion.
- Identity, RBAC, tenant isolation, session, CORS, CSRF and rate-limit tests.
- API integration from the actual non-production origin.
- GIS source provenance, OSM/ODbL obligations, route/stop verification, tenant filtering and publication/revocation behavior.
- Cargo retention/deletion interlocks and legal/privacy evidence (without activating production retention or deletion).
- Ledger invariants and payment-disabled behavior.
- Backup/restore, monitoring, alerting, performance and recovery evidence.
- Exact SHA, workflow run/job URLs, test counts, artifacts and checksums.

A4 does not merge or deploy. Independent review is reserved for the pre-deployment gate, not routine A2/A3/A4 work.

### A5 — Deployment

A5 requires separate Owner authorization for the specific release and environment. Before deployment:
- confirm A4 evidence against the exact release SHA;
- complete required independent review immediately before deployment;
- verify environment configuration, secrets, TLS, DNS, backups and restore readiness;
- review migrations and rollback/forward-recovery procedures;
- deploy only the approved release components;
- run production smoke checks and verify monitoring/alerts;
- record the deployed SHA and operational handover.

No A5 approval is implied by this roadmap, an A3 authorization, a successful CI run or a PR merge.

## 4. Release sequence

### Release 1 — Passenger MVP

Scope: passenger web and Android experience, passenger/operator workflows, trip discovery, booking/reservation foundations, secure API and minimum operational administration.

Release 1 may use synthetic or non-commercial flows until the external API, physical-device, legal, operational and payment gates are independently satisfied. Payment, ticket issuance, cancellation/refund and commercial activation remain disabled unless explicitly approved.

### Release 2 — Mobility and logistics

Scope: biker/vehicle operations, intercity routes, canonical GIS, verified location/route data, authorized tracking, Cargo/delivery and notifications/commission workflows.

Live tracking and public route publication require source provenance, licensing, privacy and tenant enforcement. Cargo retention/deletion requires closure of its legal/privacy gates.

### Release 3 — Business ecosystem

Scope: merchants/distributors, commerce workflows, advanced finance/reconciliation, analytics and broader IROKA advisory capabilities.

Each release has its own A4 evidence package and separate A5 authorization. Passing or deploying one release does not authorize the next.

## 5. Critical dependency order

1. Frozen A1 baseline and Owner decisions.
2. A2 repository/branch/migration/model reconciliation.
3. Core identity, authorization, tenant and database foundations.
4. Passenger API and client integration.
5. Canonical GIS and mobility integration.
6. Cargo lifecycle after core audit/identity foundations and legal/privacy evidence.
7. Finance/ledger and payment abstraction.
8. Notifications and platform administration.
9. Commerce and advanced reporting.
10. IROKA advisory expansion, always within the fail-closed read-only boundary.
11. Release-specific A4, then separately authorized A5.

## 6. Initial execution queue

| Priority | Task | Stage | Evidence required |
|---|---|---|---|
| P0 | Capture exact current `main` SHA and authoritative PR/branch states | A2 | Git refs, PR metadata, merge ancestry |
| P0 | Resolve PR #61/#62 metadata discrepancies | A2 | Head/base refs and actual merge commit ancestry |
| P0 | Reconcile Alembic revisions and model registry across candidate streams | A2 | Revision graph, duplicate/head report, model inventory |
| P0 | Produce Passenger/MITP/GIS integration matrix | A2 | API/map/runtime/provenance/tenant evidence |
| P0 | Compare Cargo alternatives without selecting either unchanged | A2 | Diff, migration collision, legal/privacy blocker matrix |
| P0 | Produce integrated A3 sequence and release blocker register | A2 | Dependency graph and acceptance criteria |
| P1 | Complete core foundation and Passenger integration | A3 | Exact-SHA tests and client/API evidence |
| P1 | Integrate canonical GIS and MITP telemetry | A3 | Migration, tenant, licensing and runtime tests |
| P1 | Resolve and implement Cargo path after required gates | A3 | Legal/DPO/Owner evidence and regression tests |
| P1 | Implement finance/ledger and notification services | A3 | Accounting and delivery tests |
| P2 | Commerce, analytics and expanded advisory workflows | A3 | Domain acceptance and security evidence |
| Release gate | Verify each release candidate independently | A4 | Exact-SHA acceptance matrix |
| Deployment gate | Deploy only the explicitly approved release | A5 | Owner authorization and deployment record |

## 7. Initial repository evidence snapshot

The following are repository observations captured while preparing this roadmap. They must be refreshed during A2 before decisions or implementation.

- `main` was observed at `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`.
- PR #61 was reported open/draft/unmerged with head `663f8281e77f5b53ea990c758388e28f4b67d2f6`, while its body records MN-series A2 closure in MN-020. Its API metadata also contains a non-null `merge_commit_sha` despite `merged=false`.
- PR #62 was reported open/unmerged with API head `67b0d630a93dee5c32e625365171b24bc25561bd`; its description names candidate SHA `ce20ea49e7d8ec245248e1ab699127bf66f9d409`. Its API metadata also contains a non-null `merge_commit_sha`. These discrepancies require Git-ref/ancestry verification.
- PR #43 is an open/draft Passenger backend/Android candidate at `b4943934e052d09c5d3c9f58926c990f344ebbab`, based on `fix/passenger-password-minimum-six` at `5640e9067aef5c8a1cb9fada32bf5123aa693162`. Its description reports CI/emulator evidence but retains external API-origin and physical-device acceptance gates.
- PR #53 is an open/draft MITP synthetic GPS foundation candidate at `6d6a2de592381cd751c52f40824a9da1dd17b07a`. It does not establish public live tracking.
- PR #50 and PR #51 are competing Cargo remediation candidates, both based on `feat/cargo-evidence-lifecycle-governance-v1` at `3662887098211ac9f0b6c4ee3c4eb2401529f74b`. Their branch histories contain the known duplicate Alembic revision collision around `0024_cargo_legal_retention`; neither is selected unchanged.
- The `main` migration directory observed in the repository tree contains revisions `0001` through `0007`. Candidate branches contain additional domain migrations and must be reconciled before integration.
- The repository metadata reported `main` as unprotected at the time of observation. Branch protection and required checks should be reconsidered as a governance/control improvement, not silently changed by this roadmap.

These observations are not a substitute for the A2 evidence package. PR metadata fields are not treated as proof of merge state where the fields conflict.

## 8. Progress and release status

This document establishes the execution sequence; it does not claim measured implementation completion.

| Stage | Status | Completion statement |
|---|---|---|
| A1 | Frozen baseline | Platform A1 v1.1 remains authoritative; v1.2 is not approved |
| A2 | Governance closed with deferred conditions; technical reconciliation refresh required | No new completion percentage asserted |
| A3 | In progress across existing candidates | No integrated completion percentage asserted |
| A4 | Not established for an integrated release candidate | Exact-SHA release acceptance remains outstanding |
| A5 | Not authorized / not ready | No deployment approval is granted |

**Deployment readiness: NOT READY.**  
**Immediate next step:** complete the read-only A2 authoritative integration baseline and publish its exact evidence before selecting or changing implementation branches.

## 9. Change control

Changes to this roadmap must preserve the frozen A1 baseline and identify the Owner decision or new evidence that justifies the change. Update this document only when the decision is explicit and traceable. Keep implementation changes, verification evidence, merge decisions and deployment authorization as separate records.
