# MN-021 — A3 Integration Execution Record

**Decision date:** 2026-12-02  
**Repository:** `akefadaka-git/maalenex`  
**A2 authority:** MN-020, Owner A2 gate disposition, commit `663f8281e77f5b53ea990c758388e28f4b67d2f6`  
**A3 authorization:** Explicit Owner authorization in the project conversation, 2026-12-02  
**Selected A3 candidate:** `feat/a3-canonical-postgis-integration`  
**A3 starting SHA:** `3c3eeb7a211e4978f95140e36f7f4da5d9e52c67`  
**Initial implementation SHA:** `6e0d9585075da54c764b39fb93e306d78d733b55`

## 1. Branch selection and rationale

The selected branch is an existing candidate, not a newly created branch. At selection it compared with canonical `main` at `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78` as 196 commits ahead / 0 behind, with main as its merge base. It contains the Passenger/MITP/GIS migration stream and recorded A3.1–A3.8 implementation and verification work.

The older Platform/Move candidate `feat/a3-maalenex-shared-platform-foundation` compares 79 ahead / 71 behind main, with merge base `0a01631a21a823b720337d1d80aa690e5df347bc`; it is not merged unchanged. Platform/Move source must be reconciled into this selected candidate with exact file and migration ancestry review.

Cargo PR #50 and PR #51 remain incompatible historical alternatives and are not admitted unchanged. A separately reconciled replacement contract is required. Cargo Legal/DPO/Owner evidence remains open and is a mandatory pre-activation gate.

## 2. A3 authorization boundaries

A3 authorization permits implementation on the selected candidate branch only. It does not authorize merging to `main`, deployment, production migrations, live-data mutation, commercial activation, external notification-provider activation, Cargo retention activation, evidence deletion or purge. A4 exact-SHA verification and A5 deployment remain separate gates.

## 3. Initial A3 implementation — D3=C model registry

Commit `6e0d9585075da54c764b39fb93e306d78d733b55` introduces domain-owned manifests for the currently selected Passenger/MITP/GIS model set, a deterministic central registry, schema-qualified table ownership, explicit table scope classification, and separate SQL-first exception inventory.

The registry fails closed on duplicate domain keys, duplicate model module ownership/import, duplicate table ownership, missing or empty table scope, duplicate SQL-first ownership, missing SQL-first reason, SQL/ORM overlap and mismatch between manifest declarations and the canonical `Base.metadata`.

The manifest scope classifications are ownership metadata, not a substitute for runtime authorization, tenant RLS, legal determinations or security acceptance. Platform/Move and Cargo manifests are not yet integrated into this first registry increment; they are subsequent A3 work packages.

## 4. Verification

The existing G1 backend workflow is configured for pushes to this selected branch and includes Ruff, PostgreSQL/PostGIS migration upgrade, metadata parity, backend tests and GIS-specific tenant/provenance/leakage checks.

- Run #890: `46842730709`
- Exact tested SHA: `6e0d9585075da54c764b39fb93e306d78d733b55`
- Initial state at record time: QUEUED
- Result: pending; no pass is claimed.

No prior CI result is carried forward as proof for this new commit.

## 5. Deferred A3 work packages

- Platform/Move branch reconciliation and integration.
- Canonical Cargo replacement model/migration, with unique revision identity and no PR #50/#51 unchanged.
- One global Alembic head with complete parent closure and tested downgrade/re-upgrade.
- Integrated model metadata parity and exact migration-to-model coverage.
- Transactional notification outbox/dispatcher/retry/dead-letter implementation.
- MN-015 shared web/Android experience implementation and route-by-route acceptance.
- External-host and physical-device acceptance.
- Cargo D01–D14 Legal/DPO/Owner evidence before any retention/deletion activation.

## 6. Non-actions

No PR was merged, no `main` ref was changed, no production environment or database was accessed, no live data was mutated, no provider was activated, and no deployment was performed.
