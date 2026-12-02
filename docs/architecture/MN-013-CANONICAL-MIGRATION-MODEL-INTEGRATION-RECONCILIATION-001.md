# MN-013 — Canonical Migration and Model Integration Reconciliation

**Artifact:** MN-013-CANONICAL-MIGRATION-MODEL-INTEGRATION-RECONCILIATION-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** DELIVERED — READ-ONLY A2 RECONCILIATION; UNIFIED GRAPH AND MODEL REGISTRY NOT VERIFIED-CLOSED  
**Repository:** `akefadaka-git/maalenex`  
**Canonical main baseline:** `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`  
**Method:** Read-only inspection of current branch refs, PR metadata, selected migration/model files, comparison results, and existing GitHub Actions logs. No source, migration, model, workflow, database, secret, or provider was changed or accessed.

## 1. Executive determination

The Owner-approved architecture direction remains controlling:

- MN-005-D01=C: design one replacement Cargo retention model; preserve PR #50 and #51 as competing historical evidence and do not merge either unchanged.
- MN-005-D02=A: conditionally use the three-stream Alembic topology: Passenger/MITP/GIS + Platform/Move + one reconciled Cargo stream.
- MN-005-D03=C: use domain-owned model manifests feeding one central registry, with import-once and metadata-integrity checks.
- MN-005-D05=A: designate one candidate A3 integration branch only after A2 closure and separate A3 authorization.

This refresh confirms that the migration work is not yet one verified graph. The Passenger/MITP/GIS candidate has strong isolated CI evidence, but the Cargo lineage branches independently from the passenger history, the Platform/Move branch is divergent from the GIS candidate, and the three current model registries are materially different. PR #50/#51 remain incompatible alternatives.

**Current A2: PARTIAL / NOT CLOSED.** This record is a design/reconciliation deliverable, not an A2 closure certificate or A3 authorization.

## 2. Refreshed branch and PR evidence

### 2.1 Passenger/MITP/GIS candidate

- Branch: `feat/a3-canonical-postgis-integration`
- Current branch head: `3c3eeb7a211e4978f95140e36f7f4da5d9e52c67`
- Comparison with main: 196 commits ahead, 0 behind.
- Code verification commit: `9750d2cba123a7c2567ef5c9bce3511f9ce0382e`
- Current branch head is two documentation-only commits after that code verification commit; compare output lists only the A3.6 integration record and Alembic ownership inventory as changed files.
- G1 run #822: `45720048934`; backend and frontend jobs succeeded. Backend evidence: 38 passed, 31 skipped, Ruff passed; Alembic metadata check, migration upgrade, full downgrade to base and clean re-upgrade passed. A3.2–A3.8 focused suites passed. Frontend evidence: 8 tests passed and production build passed.
- The run is evidence for code commit `9750d2c...`, not a new workflow run on the later documentation-only head. No current-head PR-triggered workflow run or combined commit status was returned.
- The branch's `backend/migrations/versions/0019_merge_passenger_mitp.py` is a graph-only merge of `0018_koybe_boarding_point` and `0008_mitp_tracking`. GIS revisions then continue through `0020_canonical_postgis_schema`, `0021_mitp_tracking_to_geo`, `0022_geo_publication_views`, `0023_geo_tenant_rls_permissions`, and `0024_geo_provenance_licensing`.

The separate branch `a3/canonical-postgis-tenant-access` currently compares identical to main and is not the integration candidate.

### 2.2 Separate MITP candidate

- PR #53: `feat/a3-mitp-tracking-foundation`, head `6d6a2de592381cd751c52f40824a9da1dd17b07a`.
- Open/draft; comparison with main reports 97 commits ahead and 1 behind.
- Its migration `0008_mitp_tracking` is incorporated into the Passenger/MITP/GIS merge candidate. PR #53's own description records CI and migration parity as pending. Do not treat its independent branch as separately accepted or merge it on top of the GIS candidate.

### 2.3 Platform identity/location/Move candidate

- PR #9: `feat/a3-maalenex-shared-platform-foundation`, head `bfa99939f220502d1d680f29044bc59aff602af2`; open/draft.
- PR #17: `fix/critical-location-consent-ci`, head `51193cc7635853f9da3da0de1ba34eb12771185e`; open/draft.
- PR #17 base snapshot: `f5fd9a0c0a894b1dc5810e61eb23d21b44c2b611`; current base branch `feat/a3-location-consent-foundation` is `5038b8cfd83a64d7e6ce43260b8dbb031444fd25`, one README-only commit ahead of the recorded base.
- PR #17 head is 12 commits ahead of its recorded base. Compared with PR #9 head, it is 63 commits ahead and 1 behind: the streams are divergent and require explicit ancestry reconciliation.
- The platform/Move migration family recorded in MN-005 is `0008_platform_service_registry` through `0012_account_challenge_resend_limits`, then `0013_location_consent_sessions`, `0014_move_rides`, and `0015_move_ride_service_areas`.
- PR #17 adds the `0015_move_ride_service_areas` migration. The final platform head and all migration parents must be refreshed again before any A3 work.

### 2.4 Cargo lifecycle and competing retention branches

The current Cargo ancestry is:

`0019_cargo_consignments` → `0020_cargo_dispatch_tracking` → `0021_carrier_ops_delivery` → `0022_cargo_evidence_lifecycle` → `0023_evidence_hold_review`.

Evidence:
- PR #45 head `c2debf278e682f850c13a9866722376548bc792f`; migration 0019 has parent `0018_koybe_boarding_point`.
- PR #46 head `f0f221ce0ea2226c5f2fd2d8ec519c3b2e03a59b`; migration 0020 has parent `0019_cargo_consignments`.
- PR #47 head `7ca507c5fc6e5aec05e6039a869b170abb616990`; migration 0021 has parent `0020_cargo_dispatch_tracking`.
- PR #49 head `3662887098211ac9f0b6c4ee3c4eb2401529f74b`; migrations 0022 and 0023 continue the Cargo chain.
- PR #50 head `73fee61613e533bd75d1e7e85db8689ee1a4799b`; open/draft; exact-head workflow evidence unavailable.
- PR #51 head `b81e788b55bb5c988d77412ce54f483106675e82`; open/non-draft; exact-head G1 run #691 (`45056584444`) succeeded: 155 passed, 9 skipped, 3 warnings; Ruff, empty-database upgrade, Alembic metadata check, HTTPS/session/CORS smoke, downgrade and clean re-upgrade passed.

**Confirmed collision:** PR #50 and PR #51 both declare Alembic revision ID `0024_cargo_legal_retention` with parent `0023_evidence_hold_review`, but their migration bodies and data contracts differ.

- PR #50 uses fields such as `accounting_document`, `commercial_correspondence`, `personal_data_present`, `rights_review_status`, and a rights-request schema with `requested_by_reference`, `decision`, and `reviewed_by`. Its next revision is `0025_audit_tombstone_review`.
- PR #51 uses `classification_complete`, `is_accounting_document`, `is_commercial_correspondence`, `is_ordinary_operational_evidence`, `contains_personal_data`, `rights_request_status`, and distinct privacy/transfer fields. Its rights-request schema uses `request_reference`, `assessed_by`, and `assessment_note`; it continues with `0025_cargo_evidence_rights` and `0026_cargo_evidence_dpo_controls`.

The corresponding ORM models and route/service code also use different field names and lifecycle contracts. The two branches cannot be combined by simply keeping both migrations or choosing one migration file. PR #51's green isolated CI does not resolve this conflict or establish legal/DPO approval.

**Controlling disposition:** preserve both branches unchanged as historical evidence. Design one replacement contract under D1=C before any retention implementation. Do not renumber, cherry-pick, rebase, merge, or execute either alternative during A2.

## 3. Cross-stream migration graph findings

The common foundation is `0001_g1_foundation` through `0007_operator_invites_support`.

The Passenger/MITP/GIS stream contains:
- Passenger/wallet: `0008_wallet_double_entry_ledger` through `0018_koybe_boarding_point`.
- MITP: separate root `0008_mitp_tracking`.
- Passenger/MITP graph merge: `0019_merge_passenger_mitp`, with parents `0018_koybe_boarding_point` and `0008_mitp_tracking`.
- GIS: `0020_canonical_postgis_schema` through `0024_geo_provenance_licensing`.

The Platform/Move stream contains the independent platform identity/service registry and location/Move migrations described in §2.3.

The Cargo stream begins at `0019_cargo_consignments`, whose parent is `0018_koybe_boarding_point`; it does **not** descend from `0019_merge_passenger_mitp` or the GIS head. It therefore remains a separate branch that must be joined deliberately.

Numeric filename prefixes are not Alembic revision identities. The different Cargo and GIS revision IDs sharing prefixes such as 0020–0024 are not, by themselves, a duplicate-ID error. The actual confirmed duplicate is the identical Cargo revision ID `0024_cargo_legal_retention` used by PR #50 and PR #51. Nevertheless, a single final graph must explicitly join all selected stream heads and contain no duplicate revision IDs, missing parents, cycles or unintended heads.

### Required final topology

After branch-tip refresh and replacement Cargo design, the final graph must join:
1. Verified Passenger/MITP/GIS head.
2. Verified Platform/Move head.
3. One replacement Cargo head, with the D1=C retention design.

The exact merge revision ID, filename, parents and order are deliberately **not assigned in this A2 record**. They must be derived from the selected exact migration files and checked in an executable A3 candidate. No database `alembic_version` state was inspected; no production compatibility claim is made.

## 4. Model registry reconciliation

The current registry snapshots are not interchangeable:

- GIS candidate registry blob `de92fc96e010bfe5dac05aa8832d2cdffca77bf9`: direct imports for audit, bookings, catalog, fares, fleet, identity, ledger, organizations, passengers, reservations, scheduler, support and trips. It intentionally treats the canonical `geo` schema as SQL-first/migration-managed and excludes legacy MITP source tables during metadata comparison.
- Platform/Move registry blob `48c78442410b81af0456a674c93321ee54144be6`: direct imports for audit, identity, platform accounts, organizations, catalog, fleet, trips, fares, bookings, reservations, support, platform, location and Move.
- Cargo registry blob `c24eb5c6231c3aabc6559e3bfde38e0c4ae0928c`: direct imports for audit, bookings, Cargo carrier operations, dispatch, evidence lifecycle, Cargo models, catalog, fares, fleet, identity, passenger identity, notifications, operations, organizations, reservations, support, passenger support/reports and wallet.

The manifests differ by domain and branch. No single registry snapshot currently demonstrates the complete selected union. In particular, the GIS candidate registry does not import Cargo or Platform/Move modules, and the Platform/Move registry does not import the Passenger wallet/ledger/notifications and Cargo modules shown in their respective branches.

**D3=C target (not yet implemented):**
- Each domain owns a declarative model manifest.
- One central registry discovers/loads each declared module exactly once.
- Import order and dependency handling are deterministic.
- Tests detect duplicate table names, duplicate model registration, missing modules, unregistered mapped models and unexpected metadata drift.
- A migration-to-model coverage matrix explicitly identifies ORM-managed, SQL-first and legacy migration-managed objects.
- The `geo` SQL-first exception and the three legacy MITP source tables remain explicit, narrow exceptions; they must not become broad exclusions for application-owned tables.

The current direct-import registries do not yet satisfy this hybrid-manifest target.

## 5. Canonical integration disposition

| Workstream | Current finding | A2 disposition |
|---|---|---|
| Passenger/MITP/GIS graph | One stream with merge revision; code CI evidence at 9750d2c; current tip two docs-only commits later | PARTIAL — strong isolated verification, no final three-stream graph |
| Platform/Move | Separate ancestry; PR #9 and #17 divergent | UNRESOLVED — exact combined parent graph required |
| Cargo base lifecycle | Independent 0019–0023 chain from passenger 0018 | PARTIAL — separate stream, not yet joined to GIS/platform |
| Cargo retention | PR #50/#51 share duplicate 0024 ID with incompatible bodies | BLOCKED — D1=C replacement design required |
| Model registry | Three branch-specific direct-import registries | PARTIAL — D3=C manifests not implemented |
| Unified Alembic graph | No selected Cargo replacement or verified three-stream merge | NOT VERIFIED |
| Database compatibility | No deployed `alembic_version` inspected | UNKNOWN / NOT ASSESSED |

## 6. A2 closure blockers and exact next steps

1. Complete the D1=C replacement Cargo retention specification, including multi-characteristic evidence classification, authoritative date triggers, statutory versus residual retention, rights-request semantics, legal-hold separation, DPO review, audit/tombstone minimization, backup/replica deletion semantics, safe dry-run, idempotency, kill switch and operational evidence. Do not invent statutory interpretations or unapproved retention periods.
2. Refresh the Platform/Move branch tips and PR ancestry, including PR #9 and #17, and reconcile their common parent before proposing a merge node.
3. Freeze exact tips and migration blobs for the Passenger/MITP/GIS, Platform/Move and Cargo streams.
4. Produce a migration graph manifest listing every revision ID, filename, down_revision/parents, stream ownership, source PR, exact commit and selected/superseded status.
5. Produce the D3=C domain model manifest and migration-to-model coverage matrix. Record SQL-first and legacy exceptions explicitly.
6. Prepare a graph-only proposed final merge topology and downgrade-risk register. Do not create or edit migrations until separately authorized A3.
7. Publish a single exact-SHA evidence matrix distinguishing branch CI from integrated-candidate CI.
8. Keep A2 open until all technical/documentary exit criteria are evidenced and the Owner explicitly closes A2.

## 7. Scope and non-actions

This MN-013 work is read-only reconciliation plus documentation. It did not:
- Modify application source, migration files, model files, workflows, environment files, secrets or `main`.
- Rebase, cherry-pick, retarget, merge or delete any source branch or PR.
- Create a database, connect to a hosted/production database, inspect production migration state, run migrations or seed data.
- Dispatch or rerun GitHub Actions.
- Provision hosting, map services, object storage or notification providers.
- Activate retention policies, schedulers, deletion, commercial operations or live tracking.
- Authorize A3, A4 closure, merge, deployment or A5.

## 8. Final disposition

- MN-013: DELIVERED — current branch, migration and model evidence reconciled.
- Passenger/MITP/GIS isolated candidate: strong CI evidence; not a complete three-stream integration.
- Platform/Move: divergent branch ancestry remains to be reconciled.
- Cargo retention: blocked pending D1=C replacement design.
- Hybrid model registry: target defined by D3=C; implementation absent.
- Unified migration graph: NOT VERIFIED.
- Current A2: **PARTIAL / NOT CLOSED**.
- A3: NOT AUTHORIZED by this record.
- A5: NOT AUTHORIZED.

**Immediate next deliverable:** the D1=C replacement Cargo retention specification and a machine-checkable revision/parent manifest for the three selected streams.