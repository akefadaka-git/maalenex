# MN-017 — Platform/Move Branch and Migration Topology Reconciliation

**Artifact:** MN-017-PLATFORM-MOVE-ANCESTRY-AND-INTEGRATION-RECONCILIATION-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** A2 RECONCILIATION — SOURCE BRANCHES NOT SELECTED; NO INTEGRATION MUTATION  
**Repository:** `akefadaka-git/maalenex`  
**Main baseline:** `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`  
**Scope:** PR #9 shared Platform foundation and PR #17 location-consent/Move service-area repair.

## 1. Executive result

The **migration revision sequence is compatible and sequential** across the inspected source files:

`0007_operator_invites_support` → `0008_platform_service_registry` → `0009_service_roles` → `0010_accounts_trust` → `0011_account_identity_lifecycle` → `0012_challenge_resend` → `0013_location_consent` → `0014_move_rides` → `0015_move_ride_service_areas`.

This establishes revision-parent compatibility for the inspected files. It does **not** establish that PR #9 and PR #17 can be merged without code conflicts, model drift, or missing application behavior. Their Git ancestry diverges, and their model registries and seed changes require reconciliation.

No candidate integration branch is selected. MN-005 D5=A remains binding: candidate selection occurs only after A2 closure and separate A3 authorization.

## 2. Exact PR and branch observations

### PR #9 — shared platform foundation

- PR: https://github.com/akefadaka-git/maalenex/pull/9
- State: OPEN / DRAFT / UNMERGED.
- Base branch: `feat/a3-passenger-mvp`.
- Recorded base SHA: `0a01631a21a823b720337d1d80aa690e5df347bc`.
- PR head branch: `feat/a3-maalenex-shared-platform-foundation`.
- Observed PR head: `bfa99939f220502d1d680f29044bc59aff602af2`.
- Compare recorded base → PR head: 79 ahead, 0 behind.
- Current PR head is 14 commits ahead of the body-listed A3.7 tested code SHA `cf3e86c72477a39320b90cff4c0488999e4fc177`; those 14 commits modify nine paths, including identity email delivery, backend dependencies, SMTP check script/tests, frontend package manifests/lockfile, workflow and README.
- PR body records successful exact tested SHA `cf3e86c72477a39320b90cff4c0488999e4fc177`, run #42480441967. That evidence is not exact-head evidence for current PR head `bfa99939...`.
- Current PR head lookup returned no associated PR workflow runs and no combined status entries. Therefore current PR #9 head CI is **NOT VERIFIED** by this assessment.
- PR #9 currently reports mergeable=false.

The PR's original base branch has moved: current `feat/a3-passenger-mvp` is `0a01631a21a823b720337d1d80aa690e5df347bc` plus 62 commits relative to that recorded base, so the PR head is not based on the current branch tip. This is a material ancestry reconciliation item.

### PR #17 — location consent and Move repair

- PR: https://github.com/akefadaka-git/maalenex/pull/17
- State: OPEN / DRAFT / UNMERGED.
- Base branch: `feat/a3-location-consent-foundation`.
- Recorded base SHA: `f5fd9a0c0a894b1dc5810e61eb23d21b44c2b611`.
- Current base branch SHA: `5038b8cfd83a64d7e6ce43260b8dbb031444fd25`, one README-only commit ahead of recorded base.
- PR head branch: `fix/critical-location-consent-ci`.
- Observed PR head: `51193cc7635853f9da3da0de1ba34eb12771185e`.
- Compare recorded base → PR head: 12 ahead, 0 behind.
- Exact code-verification SHA: `9f4683455faddadd9107e0bf34dd6052f1aa54a6`, run #43275551265. PR body reports 54 backend tests passed, Ruff passed, Alembic metadata parity passed and full downgrade/re-upgrade passed.
- Current PR head is one README-only commit ahead of the exact tested code SHA; no application/migration code changed in that single commit.
- PR #17 currently reports mergeable=true.

### Direct PR-head comparison

Comparing PR #9 head `bfa99939...` to PR #17 head `51193cc7...` returns DIVERGED: PR #17 head is 63 commits ahead and one behind PR #9 head, with merge base `456e181ffda82403dc6cc9a245f66d47f9a947f4`.

This is not a clean linear stack. The 63/1 comparison is ancestry evidence, not a recommendation to merge either PR into the other.

## 3. Migration parent proof

The following migration headers were fetched from the corresponding branch refs. Blob identities are included for exact auditability.

| Revision | Parent | PR | Migration blob |
|---|---|---:|---|
| `0008_platform_service_registry` | `0007_operator_invites_support` | #9 | `cd3dfe80b5b022c6e3f4958152b83839b64df7fa` |
| `0009_service_roles` | `0008_platform_service_registry` | #9 | `0de2f78f6fd90de6f5979a4518f4242c9bd2294e` |
| `0010_accounts_trust` | `0009_service_roles` | #9 | `4be1771696fd5a6f95a16b9da612dbe387038685` |
| `0011_account_identity_lifecycle` | `0010_accounts_trust` | #9 | `9a41390a5b889b529653b93967cc378457a86a3d` |
| `0012_challenge_resend` | `0011_account_identity_lifecycle` | #9 | `8fad9857fd419946ff25881014884c7bfb6818f5` |
| `0013_location_consent` | `0012_challenge_resend` | #17 | `e1573e288ac48491bbea6966d748208c39f035b4` |
| `0014_move_rides` | `0013_location_consent` | #17 | `e4808acec1559d3c72237f2d6757fce232887712` |
| `0015_move_ride_service_areas` | `0014_move_rides` | #17 | `72ed2be4890b7e5cf43caabf3e1729d12061a643` |

The source migration headers form a coherent single revision chain through 0015. The inspected graph segment has no duplicate revision ID and no missing parent within this segment. This is a source-file proof only; an integrated Alembic environment has not been executed or verified.

## 4. Application and model integration findings

### 4.1 Shared platform registry

PR #9 model registry blob `8156d005d77d0244bcc25d93106f7689a5213b29` imports the platform model module but does not import Location or Move model modules.

PR #17 base/location registry blob `48c78442410b81af0456a674c93321ee54144be6` imports Location and Move model modules but does not include the expanded Platform module import inventory from PR #9 in the same form.

**Required resolution:** one deterministic registry must import all domain-owned manifests exactly once. Preserve the D3=C target; do not resolve this by maintaining two registries or adding arbitrary import side effects.

### 4.2 Shared seed behavior

Both PRs change `backend/scripts/seed_platform_services.py`. PR #9 owns the shared service registry and service-area foundation; PR #17 changes synthetic Move service-area fixtures and policy behavior. The integrated seed must be idempotent, preserve existing rows, avoid enabling real service areas, and keep Move availability synthetic-only until separately approved.

### 4.3 Move domain behavior

PR #17 adds service-area requirements to Move ride requests and persists pickup/drop-off area codes. Its migration adds nullable foreign-key columns to preserve historical rows without inventing locations. The tested exact-head repair also fixes `started_at` persistence and keeps unverified drivers rejected.

The application integration must retain:
- required pickup and destination service-area validation;
- service-area authorization by rollout state and validity window;
- synthetic-only test/development guards;
- trusted-driver eligibility and dispatcher authorization;
- participant ownership and lifecycle transition checks;
- location consent scope, expiry and revocation;
- nullable historical service-area semantics until a separately approved backfill policy exists.

No production service activation is implied.

### 4.4 Shared application entry points

PR #9 changes application startup, identity routes and model registration. PR #17 changes Move routes, Move service/models, shared seeding and location-consent tests. The integrated result must be checked for route registration, dependency wiring, import cycles, API schema consistency, permission semantics and seed side effects.

## 5. Integration decision

**Decision for A2:** treat the eight migration revisions above as one compatible ordered schema lineage, but treat the source branches as divergent implementation candidates requiring a controlled reconciliation plan.

Do not:
- merge PR #9 or #17 unchanged;
- rebase/cherry-pick either branch during A2;
- infer that mergeable=true means integrated tests pass;
- claim PR #9's historical run verifies its current head;
- activate Move, location tracking, email delivery or any provider in production;
- make service areas or location samples live.

Candidate integration path after A2:
1. Refresh current branch refs and compare ancestry immediately before A3.
2. With separate A3 authorization, select one existing candidate branch under D5=A; do not create a disconnected implementation branch.
3. Reconcile platform/identity source changes and location/Move changes against the chosen exact base.
4. Resolve shared `model_registry.py` and `seed_platform_services.py` into the D3=C domain-manifest architecture.
5. Preserve the sequential revision IDs and parent chain unless an A3-reviewed migration graph proves a correction is required. Do not renumber the verified chain merely to make branch ancestry appear linear.
6. Run integrated exact-SHA backend, PostgreSQL migration, metadata parity, frontend, API and end-to-end checks.
7. Keep A4 verification separate from merge and A5 deployment.

## 6. A2 exit items updated

Completed by this reconciliation:
- exact PR #9 and #17 heads and bases refreshed;
- direct ancestry comparison captured;
- Platform/Move migration parents 0008–0015 fetched and recorded;
- exact migration blob SHAs recorded;
- exact-head versus historical CI evidence distinguished;
- registry and seed overlap documented.

Still open:
- choose candidate integration branch only after A2 closure and separate A3 authorization;
- reconcile the full repository migration graph across Passenger/MITP/GIS, Platform/Move and replacement Cargo;
- implement/validate D3=C manifests and one central registry during authorized A3;
- obtain current exact-head PR #9 verification if it remains an integration candidate;
- complete PR #43 subsystem closure evidence and remaining MN-012 A2 exit requirements;
- close Cargo D01–D14 legal/privacy evidence and Owner determinations;
- obtain explicit Owner A2 closure.

## 7. Final disposition

- Platform/Move migration sequence 0008–0015: **PARENT CHAIN VERIFIED FROM SOURCE FILES**.
- PR #9 current head CI: **NOT VERIFIED**; historical exact-SHA run does not cover current head.
- PR #17 code verification: **PASS on 9f468345...**; current head is one README-only commit beyond that tested SHA.
- PR #9 / PR #17 source integration: **NOT VERIFIED; ancestry diverged**.
- Unified model registry: **NOT IMPLEMENTED**.
- Final three-stream migration graph: **NOT VERIFIED**.
- A2: **PARTIAL / NOT CLOSED**.
- A3 implementation, PR merge, production activation and A5 deployment: **NOT AUTHORIZED**.
