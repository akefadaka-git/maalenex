# MN-012 — Current MN-Series A2 Final Closure Assessment

**Artifact:** MN-012-CURRENT-A2-FINAL-CLOSURE-ASSESSMENT-001  
**Version:** 1.0.0  
**Assessment date:** 2026-11-26  
**Status:** MN-SERIES RECORDS DELIVERED; CURRENT A2 PARTIAL / NOT CLOSED  
**Canonical repository:** `akefadaka-git/maalenex`  
**Main baseline:** `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`  
**Purpose:** Consolidate MN-001 through MN-011 evidence, identify the remaining closure blockers and present an honest Owner-reviewable A2 disposition.

## 1. Final determination

The MN-series documentation and reconciliation work packages MN-001 through MN-011 are now represented by versioned evidence records or identified existing records. This does **not** mean the current A2 gate is closed.

**Current A2 determination: PARTIAL / NOT CLOSED.**

Closing A2 now would overstate the state of the unified migration graph, replacement Cargo retention design, hybrid model registry, PR #43 subsystem acceptance, passenger/Android end-to-end connectivity, notification delivery architecture and independent Legal/DPO evidence.

MN-012 is therefore a final closure *assessment* and closure recommendation, not a false closure certificate. The MN-series record set can be marked delivered while the A2 gate remains open pending the listed evidence and an explicit Owner closure decision.

## 2. Immutable baseline and governance

| Item | Exact reference | Treatment |
|---|---|---|
| Canonical repository | `akefadaka-git/maalenex` | Sole repository for this assessment |
| Current main | `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78` | Read-only A2 baseline |
| Frozen platform A1 v1.1 | `22813a4510d42d4295602075abaebabc7a83369e` | Preserve; do not rewrite |
| Historical A2 record | PR #8, head `13c7e60df0712a11269c29a6884d33cb62aeecb0` | Preserve as historical CLOSED — PARTIAL disposition against its historical baseline |
| Production-readiness A1/A2 | PR #55, head `0213953d474bf9a724237a853d4a8df8b04b21bc` | A1 remains draft/not frozen; A2 partial/not closed |
| Enhanced implementation strategy | PR #57, head `d4fefdc3c180c3e41a0cfc701f465c8908f819b5` | Owner-approved planning direction; not an A1 v1.2 freeze |
| Platform A1 v1.2 amendment proposal | PR #57 | Draft/not approved/not frozen |
| MaaleNex–IROKA A1 v1.0 | Main file `docs/architecture/MAALENEX-IA-A1-SPEC-001.md` | Separate frozen intelligence architecture; preserve independently |

The historical A2 disposition is not reopened. The current production-readiness A2 is a separate assessment against the November 26 main snapshot.

## 3. MN-series completion matrix

| Record | Scope | Evidence record | Disposition |
|---|---|---|---|
| MN-001 | Reconcile frozen A1 v1.1 and proposed amendments | PR #57: A1 v1.2 change register and amendment proposal | DELIVERED / PARTIAL — v1.2 remains unapproved and unfrozen |
| MN-002 | PR/branch dependency graph and exact-SHA register | PR #57: `MN-002-PR-BRANCH-DEPENDENCY-REGISTER.md` | DELIVERED / PARTIAL — 57 PR inventory and major dependencies recorded; integration blockers remain |
| MN-003 | PR #43 exact-head evidence and subsystem acceptance | PR #55 and MN-006 | DELIVERED / PARTIAL — push CI evidence exists; PR-event and subsystem gaps remain |
| MN-004 | Competing Alembic heads and model registries | PR #58, #59 and MN-006 static graph/registry reconciliation | DELIVERED / PARTIAL — branch inventories and candidate topology recorded; final one-head graph/registry not verified |
| MN-005 | Identity/tenancy and canonical integration contract | PR #58, `MN-005-ODR-001` | DELIVERED — five Owner choices recorded; technical conditions remain open |
| MN-006 | Final read-only A2 evidence refresh | PR #59 | DELIVERED — evidence refreshed; A2 not closed |
| MN-007 | Passenger/MITP shared map contract | PR #60 | DELIVERED — Owner acceptance recorded; implementation and provenance gates remain |
| MN-008 | Passenger web/Android API flows | This record set: MN-008 | DELIVERED — end-to-end acceptance partial |
| MN-009 | Notification outbox/channels | This record set: MN-009 | DELIVERED — architecture specified; outbox/provider delivery not evidenced |
| MN-010 | Cargo evidence lifecycle | This record set: MN-010 | DELIVERED — D01–D14 and replacement requirements reconciled; Legal/DPO closure partial |
| MN-011 | Synthetic hosted-preview boundary | This record set: MN-011 | DELIVERED — boundary specified; provider/runtime/database not provisioned/verified |
| MN-012 | Final A2 closure assessment | This record | DELIVERED — current A2 explicitly remains PARTIAL / NOT CLOSED |

“Delivered” means the documentary reconciliation artifact exists on its recorded branch/PR. It does not mean its underlying subsystem has passed acceptance, been merged, deployed or received independent legal/security approval.

## 4. Owner decisions carried forward

### 4.1 MN-005 decisions

The Owner decisions recorded on 2026-11-26 remain controlling architecture direction:

| Decision | Owner choice | Effect |
|---|---|---|
| D1 Cargo retention | C — separately designed replacement | Preserve PR #50/#51 as competing evidence; do not merge either unchanged |
| D2 Alembic topology | A — conditional three-stream topology | Passenger/MITP/GIS + Platform/Move + one reconciled Cargo stream, subject to exact ancestry/graph verification |
| D3 Model registry | C — hybrid domain-owned manifests feeding one central registry | Import-once, duplicate detection, metadata completeness and migration/model coverage |
| D4 PR #43 acceptance | C — split by subsystem | No transfer of acceptance across workflow, Android, map, API or security subsystems |
| D5 A3 target | A — one candidate integration branch after A2 closure | No branch creation or implementation before A2 closure and separate A3 approval |

These are architecture decisions, not A3 implementation authorization.

### 4.2 Other governing decisions

- The enhanced implementation strategy is Owner-approved planning direction.
- Platform A1 v1.1 remains the frozen platform baseline.
- Platform A1 v1.2 remains a proposal, not approved/frozen.
- MN-007 shared map contract acceptance is recorded; its implementation and source/licensing prerequisites remain.
- Synthetic-only development/test and no-commercial-operation boundaries remain in force.
- A5 deployment is always a separate explicit Owner approval.

## 5. Consolidated material blockers

| ID | Area | Status | Closure evidence |
|---|---|---|---|
| B-01 | Platform A1 v1.2 amendment | NOT APPROVED / NOT FROZEN | Owner decision if v1.2 is to replace or amend v1.1; otherwise preserve v1.1 |
| B-02 | PR/branch integration graph | PARTIAL | Revalidated exact tips, ancestry, dependencies and one candidate integration plan |
| B-03 | Passenger/MITP/GIS migration ancestry | STATIC GRAPH PASS; integration NOT VERIFIED | Final graph validation and approved merge design |
| B-04 | Platform/Move migration ancestry | STATIC INVENTORY; integration NOT VERIFIED | Exact parent verification and graph join design |
| B-05 | Cargo retention migrations | BLOCKED | New replacement design; unique revision-ID plan; Legal/DPO and Owner review |
| B-06 | Unified Alembic graph | NOT VERIFIED | One intended head, no duplicate IDs/missing parents/cycles, downgrade implications reviewed |
| B-07 | Hybrid model registry | PARTIAL | Domain manifest ownership, import-once union, duplicate-table and metadata completeness evidence |
| B-08 | PR #43 workflow and runtime acceptance | PARTIAL | Correct PR-event coverage, non-mutating workflow permissions, exact integrated-head checks |
| B-09 | Android geolocation/session security | PARTIAL | Concurrent prompt, denial/revocation, navigation and physical-device acceptance |
| B-10 | Shared map implementation | CONTRACT ACCEPTED; IMPLEMENTATION NOT VERIFIED | Canonical GIS runtime wiring, tenant boundary, source/licence/provenance and operator route data |
| B-11 | Passenger API end-to-end | NOT VERIFIED | Connected HTTPS test origin, CORS/cookie/CSRF, synthetic journey on physical Android |
| B-12 | Notification delivery | PARTIAL | Transactional outbox, worker/retry/idempotency tests and approved channel/consent policy |
| B-13 | Cargo D01–D14 | PARTIAL / UNRESOLVED | Complete DPIA, ECA/legal determinations, DPO decision, notices, contracts, hosting/transfer evidence and operational procedures |
| B-14 | Synthetic hosted preview | NOT PROVISIONED | Owner-approved isolated preview resources, roles, origin, secret custody and acceptance evidence |
| B-15 | Independent security acceptance | NOT RUN | Independent security review of integrated candidate |
| B-16 | Integrated release candidate | NOT RUN | One exact candidate SHA with full backend/frontend/Android/migration/security evidence |

## 6. A2 exit criteria

The following minimum evidence is required before requesting A2 closure:

1. Refresh exact branch tips and PR metadata immediately before integration planning.
2. Finalize the static three-stream Alembic graph and verify unique revision IDs, all parents, one intended head and downgrade implications.
3. Complete the hybrid model manifest and prove every selected model is imported exactly once with metadata completeness.
4. Produce the replacement Cargo retention design required by MN-005-D01=C and reconcile it to D01–D14; retain independent Legal/DPO determinations as separate approval evidence.
5. Close PR #43's A2 acceptance gaps by subsystem, including PR-event coverage, workflow writeback review, Android geolocation lifecycle, API origin/session boundary and map data provenance.
6. Carry MN-007's accepted renderer/data-boundary contract into the integration design without treating it as implementation evidence.
7. Complete the MN-008/009 acceptance architecture and keep external notification channels disabled until approved.
8. Keep MN-011 preview resources separate from production; any resource provisioning, remote database access or migration requires separate authorization.
9. Publish a consolidated evidence matrix with exact SHAs, PR states, test links, missing evidence, responsible decision and explicit residual risk.
10. Obtain the Owner's explicit A2 closure decision.

A2 closure does not authorize A3 implementation. The Owner's D5 direction permits one candidate integration branch only after A2 closure; A3 still requires its own explicit authorization. A5 remains separately gated.

## 7. Scope and non-actions

This final assessment and the MN-008–MN-012 records are documentation-only. They do not:

- Modify application source, migration files, models, workflows, environment files or secrets.
- Modify or merge `main`.
- Rebase, cherry-pick, retarget, merge or delete any existing branch/PR.
- Run migrations, seeds, database queries against hosted/production databases or data mutations.
- Dispatch or rerun GitHub Actions.
- Provision hosting, database, domains, map services or notification providers.
- Activate real passenger data, payment collection, ticket issuance, boarding, live tracking or commercial operations.
- Approve external submission of Cargo evidence.
- Authorize A3 or A5.

## 8. Final disposition

| Gate | Final status |
|---|---|
| MN-001–MN-011 documentary records | DELIVERED, with item-specific partial/unresolved findings retained |
| MN-012 closure assessment | DELIVERED |
| Current MN-series A2 | **PARTIAL / NOT CLOSED** |
| Historical A2 record | PRESERVED — CLOSED / PARTIAL against its historical baseline |
| Frozen platform A1 v1.1 | PRESERVED |
| Platform A1 v1.2 | DRAFT / NOT APPROVED / NOT FROZEN |
| A3 implementation | NOT AUTHORIZED by this record |
| A4 acceptance | PARTIAL; future execution separately controlled |
| A5 deployment | NOT AUTHORIZED |

**Final recommendation:** retain the current MN-series A2 as OPEN / PARTIAL. Do not issue an A2 closure claim until the technical and documentary exit criteria above are evidenced and the Owner explicitly closes the gate.

---

## 9. 2026-12-02 exact-ancestry and subsystem evidence refresh

This addendum supersedes stale status references above only where newer exact evidence is explicitly recorded. It does not close A2.

### 9.1 Platform/Move migration chain

MN-017 fetched the source migration headers and blob identities. The Platform/Move revision sequence is parent-compatible from `0007_operator_invites_support` through `0015_move_ride_service_areas`:

`0007` → `0008_platform_service_registry` → `0009_service_roles` → `0010_accounts_trust` → `0011_account_identity_lifecycle` → `0012_challenge_resend` → `0013_location_consent` → `0014_move_rides` → `0015_move_ride_service_areas`.

This is source-file parent proof, not integrated Alembic execution. PR #9 and PR #17 remain open/draft and their implementation histories diverge. PR #9 current head CI is not verified; PR #17 code CI passed at SHA `9f4683455faddadd9107e0bf34dd6052f1aa54a6`, with its current head one README-only commit later.

### 9.2 Passenger, notification and GIS ancestry

MN-019 fetched the Passenger revision chain `0008_wallet_double_entry_ledger` through `0018_koybe_boarding_point`, including exact parent relationships and migration blob SHAs. PR #38's notification inbox implementation is an ancestor of PR #43 current head.

The current PR #43 head `b4943934e052d09c5d3c9f58926c990f344ebbab` has successful backend run #889 (`46238840520`) and Android run #266 (`46238840642`), documented in MN-018. Backend: 112 passed, 1 deprecation warning, 0 skipped; migration upgrade, metadata parity, full downgrade/re-upgrade and CI-local HTTPS CORS/cookie/CSRF smoke passed. Android: 12 unit tests passed, APK/lint and Android 15 emulator launch passed; MapLibre loaded a synthetic Addis fixture with 4 markers and 3 interactions. OSV scanned 348 packages and reported no issues.

However, PR #43 is 749 commits ahead and 6 behind current main, so it is divergent/stale relative to main. The GIS candidate branch `3c3eeb7a211e4978f95140e36f7f4da5d9e52c67` is 196 ahead / 0 behind main, but comparing it with PR #43 yields 202 ahead / 749 behind, with merge base `78884c0f2609edbfc94a24e42d84824bff9eed20`. The two source histories are not a clean linear stack.

The passenger notification inbox is present; a separate transactional outbox, dispatcher, delivery-attempt ledger and retry/dead-letter workflow are not evidenced. Email/SMS remain disabled.

### 9.3 Cargo architecture

MN-014 defines the single replacement Cargo evidence/retention contract. PR #50 and #51 still collide on `0024_cargo_legal_retention` from `0023_evidence_hold_review` and remain historical alternatives. Neither is selected or merged unchanged. Legal/DPO/Owner determinations and replacement implementation remain open.

### 9.4 Updated A2 exit status

| Exit item | Updated status |
|---|---|
| Platform/Move 0008–0015 parent chain | SOURCE PARENT CHAIN VERIFIED |
| Passenger 0008–0018 parent chain | SOURCE PARENT CHAIN VERIFIED |
| Passenger/MITP/GIS merge and GIS 0019–0024 | SOURCE GRAPH RECORDED; INTEGRATION AGAINST CURRENT PR #43 DIVERGENT |
| Cargo 0019–0023 | SOURCE PARENTS VERIFIED; replacement 0024 design only |
| Global three-stream graph | NOT VERIFIED |
| D3=C domain manifests and one central registry | SPECIFIED; NOT IMPLEMENTED/VERIFIED |
| PR #43 backend/Android exact-head CI | PASS at current recorded head |
| PR #43 external-host and physical-device acceptance | NOT VERIFIED |
| Notification outbox/dispatcher | NOT EVIDENCED AS IMPLEMENTED |
| Cargo D01–D14 Legal/DPO/Owner evidence | PARTIAL / UNRESOLVED |
| Explicit Owner A2 closure | NOT RECEIVED |

**Updated determination: A2 remains PARTIAL / NOT CLOSED.** No candidate A3 branch is selected. A3 implementation and A5 deployment remain separately unauthorized.


---

## 10. 2026-12-02 model ownership and migration-to-model coverage refresh

**Assessment mode:** read-only source inspection plus documentation update only.  
**Coverage artifact:** MN-016-UNIFIED-MIGRATION-MODEL-MANIFEST-001.yaml, section model_ownership_coverage.  
**Result:** migration-to-model coverage is materially expanded, but is **not complete** and is not evidence of a unified integrated registry.

### 10.1 Confirmed model ownership

| Stream | Migration scope | Observed ownership / model mapping | Status |
|---|---|---|---|
| Passenger/MITP/GIS | Passenger wallet 0008, identity 0009, support 0010, notifications 0013, scheduler 0015 | Wallet ledger; Passenger identity/support/notification; Operations scheduler models | MAPPED |
| Passenger/MITP/GIS | Passenger reports 0011 | passenger_reports and passenger_report_attachments → PassengerReport and PassengerReportAttachment | MAPPED; migration blob 868e435f82f43dc45ca647a53bc2b4b678d4d130 |
| Passenger/MITP/GIS | Wallet index 0012 | Existing LedgerAccount mapping | MAPPED; no new table |
| Passenger/MITP/GIS | Booking ownership 0014 | Existing bookings model, with migration-added ownership columns | Registered domain; exact model source not re-fetched |
| Passenger/MITP/GIS | Fleet compliance 0016 | vehicle_compliance_documents → VehicleComplianceDocument; trip_operational_exceptions → TripOperationalException; seat_layout_versions alteration → SeatLayoutVersion | MAPPED; migration blob 6ede8bbaec61109ac31e524ff36d172cb0ab7317 |
| Passenger/MITP/GIS | Map geometry and Koybe point 0017–0018 | Legacy Location, Terminal, Route, RouteStop in catalog.models | MAPPED to legacy public tables |
| Passenger/MITP/GIS | MITP 0008_mitp_tracking | tracking_devices, vehicle_device_assignments, vehicle_telemetry | Legacy SQL/source-table exception; no ORM mapping observed |
| Passenger/MITP/GIS | GIS 0020–0024 | geo.*, geo_audit.*, views, roles, RLS and provenance objects | SQL-first exceptions; not ORM entities |
| Platform/Move | Platform 0008–0009 | Platform services, service areas, availability, service-role assignments | MAPPED |
| Platform/Move | Platform identity/trust 0010–0011 | Platform account, identifier, credential, trust, session, challenge and login-attempt models | MAPPED |
| Platform/Move | Challenge resend 0012 | account_challenge_requests | UNMAPPED in inspected identity.accounts module; owner/class or explicit Core-only exception required |
| Platform/Move | Location consent 0013 | Consent, session and synthetic sample models | MAPPED |
| Platform/Move | Move 0014–0015 | MoveRide, including service-area columns | MAPPED |
| Cargo | Cargo 0019–0021 | Consignment, dispatch/tracking, carrier profile, delivery proof and exception models | MAPPED |
| Cargo | Cargo evidence 0022–0023 | Evidence, holds, deletion requests, access grants, retention policies; hold review escalation field | MAPPED |
| Cargo | Competing legal retention 0024 | Same revision ID in PR #50 and PR #51, with different schema/model contracts | CONFLICT; no selected mapping |
| Cargo | PR #51 rights request 0025 | cargo_delivery_evidence_rights_requests | UNMAPPED in inspected evidence model module |
| Cargo | PR #50 0025 / PR #51 0026 | Column-only additions to cargo_delivery_evidence | Candidate fields appear in their respective model variants; alternatives remain mutually exclusive |

The machine-readable matrix records module names, exact migration/model blob SHAs where fetched, and whether each row is mapped, SQL-first, partially evidenced or unresolved. It deliberately does not turn missing evidence into a pass.

### 10.2 Registry ownership findings

The inspected registry blobs are not a unified registry:

- PR #9: 8156d005d77d0244bcc25d93106f7689a5213b29 imports Platform but omits Location/Move.
- PR #17: 48c78442410b81af0456a674c93321ee54144be6 adds Location/Move, but its source ancestry diverges from PR #9.
- Passenger PR #43: bb72ab9926c06d2085bbd9e5c70b48c1ce6c262b imports passenger identity, notification, support/report, wallet and other passenger domains, but not Platform/Move/Location or the legacy MITP source tables.
- GIS candidate: de92fc96e010bfe5dac05aa8832d2cdffca77bf9.
- Cargo registry: c24eb5c6231c3aabc6559e3bfde38e0c4ae0928c.

D3=C remains the accepted target architecture, not an implemented or verified result. No domain-owned manifest set, deterministic import-once union, duplicate-table check or metadata-completeness proof has been evidenced.

### 10.3 Coverage gaps — superseded by the 2026-12-02 exact-source refresh

The earlier A2 snapshot identified possible missing mappings for Platform account_challenge_requests and Cargo cargo_delivery_evidence_rights_requests, and incomplete source recovery for Passenger reports and Fleet compliance. Exact source inspection in section 12 resolves those four items:

- account_challenge_requests maps to AccountChallengeRequest in app.domains.identity.accounts.
- cargo_delivery_evidence_rights_requests maps to CargoDeliveryEvidenceRightsRequest in both PR50 and PR51 variants; the variants have different field contracts.
- Passenger 0011 report tables map to PassengerReport and PassengerReportAttachment.
- Passenger 0016 fleet/trip tables map to VehicleComplianceDocument, TripOperationalException and SeatLayoutVersion.

The remaining non-ORM items are explicit SQL-first exceptions: MITP legacy source tables, GIS geo/geo_audit schema objects and database-native roles, grants, views, policies and extensions. A global metadata-coverage proof still requires the A3 integrated graph and central registry implementation.

## 11. Consolidated A2 closure evidence register — current disposition

This register separates **A2 closure blockers** from **downstream A3/A4/A5 acceptance**. Implementation work is not being pulled into A2, and the user's stage gates remain controlling.

| Priority | Evidence ID | A2 closure item | Current evidence / gap | Required closure evidence | Disposition |
|---:|---|---|---|---|---|
| P0 | A2E-01 | Exact three-stream source graph | Passenger/MITP/GIS, Platform/Move and Cargo source lineages are recorded, but candidate histories are divergent and no selected integrated graph exists | Re-fetch exact candidate refs; verify all revision IDs, parent arrays, merge nodes, cycles, unintended heads and downgrade implications in one static graph report | BLOCKING |
| P0 | A2E-02 | Migration-to-model ownership | MN-016 matrix records observed table/model mappings and explicit SQL-first exceptions; unresolved mappings remain for Platform account_challenge_requests and Cargo rights requests | Resolve each named gap with exact source blob evidence or an explicit, owned SQL/Core-only exception; demonstrate full table coverage for the proposed graph | BLOCKING |
| P0 | A2E-03 | D3=C central registry architecture | Five distinct candidate registry blobs; no domain-owned manifests or single import-once union demonstrated | Complete the A2 registry contract: domain ownership inventory, manifest paths, deterministic import order, duplicate table/model rules, metadata/tenant ownership rules and SQL-first exception register | BLOCKING |
| P0 | A2E-04 | Cargo replacement retention governance | PR #50 and #51 both claim 0024_cargo_legal_retention but define different schema and follow-on revisions; PR #51 also adds an unmapped rights-request table | Preserve both as historical alternatives; reconcile MN-014 replacement design to D01–D14; obtain required Legal/DPO/Owner determinations and identify the one approved A3 schema contract | BLOCKING |
| P1 | A2E-05 | Frozen platform scope | Platform A1 v1.1 remains frozen; v1.2 remains draft/unapproved | Preserve v1.1 as A2 scope and explicitly defer v1.2, or obtain separate Owner approval for a versioned amendment; do not silently replace the frozen baseline | BLOCKING only if v1.2 is required for this integration |
| P1 | A2E-06 | Explicit Owner A2 closure | No explicit Owner closure decision is recorded | Present the completed evidence register, residual risks and exact references for Owner disposition; record explicit A2 closure or continued-open decision | BLOCKING |

### 11.1 Downstream gates — tracked, not A2 closure blockers

| Stage | Item | Current evidence | Required later evidence |
|---|---|---|---|
| A3 | Hybrid registry and model manifests | Architecture specified; not implemented | Implement only after A2 closure and separate A3 authorization; import-once and duplicate-table tests |
| A3 | Integrated migration graph | Source parent chains recorded; no integrated Alembic graph | One approved candidate, unique revisions, one intended head, migration upgrade/downgrade/re-upgrade tests on isolated test data |
| A3 | Passenger notification delivery | Inbox/preferences exist; transactional outbox/dispatcher/retry ledger not evidenced | Implement from MN-009 after A3 authorization; keep external channels disabled pending policy approval |
| A3 | Unified product UI and capabilities | MN-015 is a specification, not implementation evidence | Implement shared web/Android design and role workflows only within approved A3 scope |
| A4 | Passenger hosted API and Android device acceptance | PR #43 CI passed at its recorded exact head; external hosted API and physical-device acceptance remain unverified | Exact integrated-SHA HTTPS/CORS/cookie/CSRF and passenger journey checks; physical Android geolocation permission/revocation/session tests |
| A4 | GIS provenance and map runtime | SQL-first schema and synthetic MapLibre fixture evidence exist; full integrated tenant/provenance acceptance is not established | Exact integrated-SHA tenant isolation, provenance/licensing, map publication and operational data tests |
| A4 | Cargo evidence lifecycle | Candidate CI evidence exists for one historical alternative; no approved replacement integration | Exact integrated-SHA storage isolation, holds, rights requests, retention, deletion and restore/rollback acceptance |
| A5 | Independent security review and deployment | Not run; no deployment authorization | Conduct independent review immediately before deployment, then obtain separate explicit A5 authorization |

### 11.2 Scope and non-actions for this refresh

This refresh inspected source files and migration declarations through GitHub and changed only MN-016 and MN-012 documentation on the existing A2 documentation branch. It did not modify application source, models, migrations, workflows, runtime configuration, secrets, databases, object storage or production services. It did not run migrations, dispatch workflows, merge/rebase/cherry-pick branches, select an A3 branch, implement features, provision services or deploy.

### 11.3 Final A2 disposition

- Model ownership and migration-to-model coverage: **ENUMERATED SOURCE MAPPINGS RECONCILED; integrated metadata parity remains A3 verification**.
- Unified three-stream migration graph: **NOT VERIFIED**.
- D3=C hybrid registry: **SPECIFIED; NOT IMPLEMENTED/VERIFIED**.
- Cargo replacement retention: **DESIGN SPECIFIED; LEGAL/DPO/OWNER EVIDENCE AND UNIQUE REVISION CONTRACT OPEN**.
- Current A2: **PARTIAL / NOT CLOSED**.
- A3 implementation: **NOT AUTHORIZED**.
- A5 deployment: **NOT AUTHORIZED**.

The next A2 action is to resolve the named model-coverage exceptions and finish the static three-stream graph/registry contract on exact refs. No implementation branch is selected by this assessment.


---

## 12. Final A2 reconciliation refresh — 2026-12-02

### 12.1 Two migration-to-model gaps resolved

Exact source inspection resolves both previously reported gaps:

| Migration/table | Owning ORM class | Exact source evidence | Disposition |
|---|---|---|---|
| Platform 0012_challenge_resend / account_challenge_requests | AccountChallengeRequest in app.domains.identity.accounts | Migration blob 8fad9857fd419946ff25881014884c7bfb6818f5; model blob 7f62132d15b4e7afb27eb295973f41c2f234001e | MAPPED; all five table columns correspond |
| Cargo rights-request table | CargoDeliveryEvidenceRightsRequest in app.domains.cargo.evidence_lifecycle | PR50 model blob 022feb4e3d45a1174eaf8b1ed24689b2749d0e65; PR51 model blob 3de847294781b845bddd1e52b5d453e60ec92ea9; PR51 migration blob d60540f79422a9f5eff9a4dc4aa5cf816d88b668 | MAPPED in both alternatives; schema contracts differ |

The Cargo rights-request table was previously incorrectly labelled unmapped. Both alternatives contain an ORM class; the remaining issue is that their fields and workflow vocabulary differ. The canonical replacement must choose one coherent contract. No application source was changed.

### 12.2 Static three-stream migration DAG and exact branch ancestry

The source migration parent relationships have now been reconciled for the enumerated candidate migrations:

- Passenger wallet/identity/support/reports/notifications/booking/operations/fleet/map chain: 0008_wallet_double_entry_ledger through 0018_koybe_boarding_point.
- MITP tracking joins the Passenger chain at graph-only revision 0019_merge_passenger_mitp, with exact parents 0018_koybe_boarding_point and 0008_mitp_tracking.
- GIS then continues 0020_canonical_postgis_schema through 0024_geo_provenance_licensing.
- Platform/Move is a separate chain from 0007_operator_invites_support through 0008_platform_service_registry, 0009_service_roles, 0010_accounts_trust, 0011_account_identity_lifecycle, 0012_challenge_resend, 0013_location_consent, 0014_move_rides and 0015_move_ride_service_areas.
- Cargo branches from 0018_koybe_boarding_point through 0019_cargo_consignments, 0020_cargo_dispatch_tracking, 0021_carrier_ops_delivery, 0022_cargo_evidence_lifecycle and 0023_evidence_hold_review.
- Cargo's two candidate 0024_cargo_legal_retention descendants remain mutually exclusive. Neither is admitted into the canonical graph.

The exact comparison evidence establishes that migration parent references must not be confused with Git commit ancestry. Candidate histories are divergent:

| Comparison | Exact result | Consequence |
|---|---|---|
| PR #43 vs GIS candidate | 202 ahead / 749 behind; merge base 78884c0f2609edbfc94a24e42d84824bff9eed20 | Not a clean linear stack |
| PR #43 vs main | 749 ahead / 6 behind; same merge base | PR #43 is stale/divergent from current main |
| GIS candidate vs main | 196 ahead / 0 behind | GIS branch is based on current main but does not include PR #43 history |
| Cargo PR #49 vs main | 793 ahead / 6 behind; merge base 78884c0f2609edbfc94a24e42d84824bff9eed20 | Cargo source ancestry diverges from main |
| Passenger PR #43 vs Cargo PR #49 | 121 ahead / 77 behind; merge base 20c855b881e30aacf97dbb0d8fbb85755eb7bdf5 | Divergent source branches despite declared migration parent chain |
| Platform PR #9 vs PR #17 | PR #17 63 ahead / 1 behind; merge base 456e181ffda82403dc6cc9a245f66d47f9a947f4 | Registry/migration integration cannot assume one branch contains the other |
| Platform PR #9 vs main | 79 ahead / 71 behind; merge base 0a01631a21a823b720337d1d80aa690e5df347bc | Platform branch requires later A3 reconciliation against selected baseline |
| Platform PR #17 vs main | 141 ahead / 71 behind; same merge base | Location/Move candidate is also divergent |

**Static DAG conclusion:** the revision parent edges for the enumerated source migrations are reconciled. There is no observed final merge revision joining GIS, Platform/Move and Cargo into one global Alembic head. The integrated head count is therefore **NOT ASSERTED**, not guessed. A3 must establish the exact integrated graph on an approved branch, with a unique revision set, complete parent closure, no cycles, one intended head, and verified downgrade/re-upgrade behaviour. No branch is selected in A2.

### 12.3 D3=C central registry ownership contract

The D3=C architecture contract is now finalized as an A2 design decision in MN-016:

- Each bounded domain owns its model-module manifest and table-ownership declarations.
- The central registry is owned by Platform/backend integration and is the only registry imported by Alembic metadata setup.
- It imports manifests in deterministic domain-key order and imports each model module once.
- It rejects duplicate module imports, duplicate schema-qualified table identities, conflicting domain ownership, missing tenant/organization ownership metadata, missing migration coverage, circular imports and unregistered ORM tables.
- SQL-first GIS/MITP/database-native objects are inventoried separately; they are not forced into ORM classes.
- The central registry must expose one canonical Base/MetaData object; domains must not create parallel metadata registries.

Domain ownership is enumerated in MN-016 for Passenger Identity, Bookings, Support, Reports, Notifications, Wallet, Operations, Fleet, Trips, legacy Catalog, Platform Services, Platform Identity/Trust, Location Consent, Move, Cargo Consignments, Cargo Dispatch, Cargo Carrier Operations and Cargo Evidence Lifecycle.

Explicit SQL-first exceptions include:
1. MITP legacy source tables: tracking_devices, vehicle_device_assignments and vehicle_telemetry, retained as migration/backfill/quarantine/rollback sources.
2. GIS PostGIS schema objects, geo_audit.events, publication views, reader roles, tenant RLS policies, permissions and geo.source_evidence.
3. Database-native extensions, triggers, roles, grants and SQL views, each separately inventoried and verified.

**D3=C status:** A2 ownership contract finalized; domain manifest files and the unified registry implementation are not evidenced as present. Implementation remains A3 work, not an A2 source change.

### 12.4 Cargo replacement-retention governance reconciliation

The A2 architecture reconciliation for Cargo is complete:

- MN-005-D01=C controls: one separately reconciled replacement model.
- PR #50 and PR #51 are preserved as historical alternatives.
- Both use revision ID 0024_cargo_legal_retention with parent 0023_evidence_hold_review, but their migration bodies and rights-request workflows differ.
- PR #50 creates rights requests in revision 0024 and uses requested_by_reference / decision / decision_reason / reviewed_by / reviewed_at.
- PR #51 adds retention fields in 0024, creates rights requests in 0025, and adds DPO deletion-suspension controls in 0026; its rights-request vocabulary is request_reference / assessed_by / assessed_at / assessment_note.
- PR #51 exact-head CI run #691 (45056584444) passed 155 tests with 9 skipped. PR #50 exact-head CI was not verified. Neither CI result selects a canonical legal model.

The canonical replacement contract is versioned and inactive by default; uses multi-axis classification and authoritative trigger dates; applies the latest applicable mandatory retention deadline where classes overlap; keeps rights requests and legal holds separate; uses a fail-closed deletion interlock; reconciles primary, replica, backup and restore copies; and maintains separate minimized audit, tombstone and destruction-certificate classes.

**Important distinction:** architecture reconciliation is closed; legal/privacy/Owner governance is not closed. The PR #52 controlled review package is open/draft and has no recorded pull-request reviews. Its C06 evidence records ten years for tombstones as a professional determination, five years for audit logs as a professional recommendation, and no determined destruction-certificate period. These are not universal statutory periods or Owner activation approval. D01 remains unresolved; D02 undetermined; D03/D04 partial; D05–D08 unresolved; D09 software-only partial; D10 engineering-only partial; D11/D12 partial; D13/D14 partial. Production retention activation, deletion and purge remain disabled.

### 12.5 Consolidated A2 closure evidence register — Owner disposition

| ID | Priority | Closure item | Current evidence | Required Owner disposition / remaining evidence | Status |
|---|---:|---|---|---|---|
| A2E-01 | P0 | Static three-stream migration DAG | Enumerated source revision parent edges reconciled; exact branch comparisons and divergence recorded in MN-016 | Accept the recorded source topology and acknowledge that one global Alembic head is an A3 deliverable after branch selection | TECHNICAL A2 EVIDENCE COMPLETE; OWNER ACCEPTANCE PENDING |
| A2E-02 | P0 | Migration-to-model ownership | Both previously unmapped tables now mapped; GIS/MITP SQL-first exceptions explicitly owned; Passenger 0011 and 0016 mappings verified | Accept D3 ownership inventory and SQL-first exception register; full integrated metadata parity remains A3 verification | TECHNICAL A2 EVIDENCE COMPLETE; OWNER ACCEPTANCE PENDING |
| A2E-03 | P0 | D3=C registry ownership contract | Domain ownership inventory, deterministic central registry rules, duplicate checks and SQL-first contract recorded in MN-016 | Accept the design contract; implementation and import-once/duplicate-table tests remain A3 | DESIGN COMPLETE; OWNER ACCEPTANCE PENDING |
| A2E-04 | P0 | Cargo replacement architecture | PR50/PR51 exact migration/model differences reconciled; one replacement contract specified in MN-014; neither alternative selected | Accept the replacement architecture as A3 input; separately obtain Legal/DPO determinations and approve any retention schedule before activation | ARCHITECTURE COMPLETE; LEGAL/DPO/OWNER GOVERNANCE OPEN |
| A2E-05 | P0 | Cargo D01–D14 evidence closure | PR52 controlled package and CSV identify D01–D14 source status; C06 qualifications preserved; PR52 remains open/draft with no reviews | Verify missing source records, signatures, DPO threshold/DPIA, licensing, residency/transfers, processor agreements, SOPs and Owner acceptance; do not label unresolved items closed | OPEN |
| A2E-06 | P1 | Frozen platform A1 scope | A1 v1.1 frozen; v1.2 remains draft/unapproved | Confirm v1.1 remains the integration scope or separately approve a versioned amendment if v1.2 is required | OWNER CONFIRMATION REQUIRED |
| A2E-07 | P0 | Explicit A2 gate decision | Updated MN-012/MN-014/MN-016 provide the technical evidence and residual-risk register | Owner records one explicit outcome: A2 CLOSED with stated deferred A3/A4 conditions, or A2 REMAINS OPEN with named evidence and owner | NOT YET RECORDED |

### 12.6 Owner decision record — deliberately unsigned

**Decision requested:** review the evidence above and record the A2 gate outcome. This record contains no pre-filled approval.

| Decision field | Required record |
|---|---|
| A2 gate outcome | CLOSED / REMAINS OPEN |
| Accepted source topology | Passenger/MITP/GIS + Platform/Move + Cargo; exact divergence acknowledged |
| D3=C design | ACCEPT / RETURN WITH REASONS |
| Cargo replacement architecture | ACCEPT AS A3 INPUT / RETURN WITH REASONS |
| Cargo Legal/DPO status | OPEN until authenticated determinations and missing D01–D14 evidence are accepted |
| Deferred A3 conditions | Explicitly list integrated graph, manifest implementation, schema/model parity, and migration tests |
| Owner decision reference | Signed/attributed decision ID, date and version — NOT PROVIDED |
| Owner approval | NOT RECORDED |

No Owner approval is inferred from the request to prepare this register. No Legal/DPO determination is inferred from engineering documentation or historical reviewer summaries.

### 12.7 Final A2 disposition

- Two model ownership gaps: **RESOLVED BY EXACT SOURCE MAPPING**.
- Enumerated migration parent graph: **RECONCILED**.
- Git branch ancestry: **EXACTLY COMPARED; CANDIDATE HISTORIES DIVERGE**.
- D3=C registry ownership contract: **FINALIZED AS A2 DESIGN; NOT IMPLEMENTED**.
- Cargo replacement architecture: **RECONCILED; PR #50/#51 NOT SELECTED**.
- Cargo Legal/DPO/Owner governance: **PARTIAL / OPEN**.
- A2 Owner gate: **PENDING EXPLICIT OWNER DISPOSITION**.
- A3 implementation, branch selection, merge and A5 deployment: **NOT AUTHORIZED**.

This is the current complete A2 evidence package for Owner disposition. It does not claim a unified integrated Alembic head, an implemented central registry, a closed Cargo legal/privacy file or a deployment-ready product.
