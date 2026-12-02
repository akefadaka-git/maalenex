# MN-018 — PR #43 Passenger API, Android and MapLibre Exact-Head Acceptance Reconciliation

**Artifact:** MN-018-PR43-PASSENGER-ANDROID-MAP-EXACT-HEAD-ACCEPTANCE-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** A2 SUBSYSTEM EVIDENCE REFRESH — EXACT-HEAD CI PASS; END-TO-END / PHYSICAL-DEVICE / SECURITY GATES PARTIAL  
**Repository:** `akefadaka-git/maalenex`  
**PR:** #43 — https://github.com/akefadaka-git/maalenex/pull/43  
**Current head:** `b4943934e052d09c5d3c9f58926c990f344ebbab`  
**Base:** PR #41 head `5640e9067aef5c8a1cb9fada32bf5123aa693162`  
**Method:** Read-only retrieval of current PR metadata, exact-head workflow runs, complete job logs and artifact metadata. No workflow was dispatched and no source/database/provider was changed.

## 1. Executive result

PR #43's current head is now verified by two successful GitHub Actions workflows:
- Backend run #889 / run ID `46238840520`.
- Android run #266 / run ID `46238840642`.

This is stronger and newer evidence than the stale PR description previously cited. The PR description has been updated to reflect current head and run IDs. PR #43 remains OPEN / DRAFT / UNMERGED.

This closes the exact-head CI evidence gap for the backend and Android CI subsystems at this PR head. It does **not** close all A2 acceptance criteria: external-host API connectivity, physical-device acceptance, full geolocation lifecycle, operator route provenance and independent security review remain separate.

## 2. Exact branch and workflow evidence

### Branch and ancestry
- Current PR head: `b4943934e052d09c5d3c9f58926c990f344ebbab`.
- Base branch: `fix/passenger-password-minimum-six`.
- Base SHA: `5640e9067aef5c8a1cb9fada32bf5123aa693162`.
- PR #41 remains OPEN / DRAFT / UNMERGED at that exact base SHA.
- PR #43 remains OPEN / DRAFT / UNMERGED; GitHub reports mergeable=true.
- The old PR description referenced `1bbb5dc53be9fa5c81615c69e888b92f40584d45`; current head is 66 commits ahead of that older reference. Old evidence must not be used as a proxy for the current head.

### Backend run #889
- Run ID: `46238840520`.
- Exact SHA: `b4943934e052d09c5d3c9f58926c990f344ebbab`.
- Job ID: `141270887335`.
- Job conclusion: SUCCESS.
- Pytest: 112 passed, 1 warning, 0 skipped.
- Ruff: passed.
- Production API container image build: passed.
- Local S3-compatible storage service: started and exercised by workflow.
- Empty-database migration upgrade: passed.
- Alembic metadata parity: passed.
- Full downgrade to base and clean re-upgrade: passed.
- HTTPS passenger API smoke: passed for readiness, exact-origin credentialed CORS, Secure/SameSite=None cookies, registration, CSRF-protected profile update and authenticated session retrieval.
- Warning: Starlette/httpx TestClient deprecation. This is a warning, not a failed gate.

The HTTPS smoke uses a CI-local API endpoint `https://127.0.0.1:8443` and Android appassets origin. It does not prove an externally hosted test API or production endpoint.

### Android run #266
- Run ID: `46238840642`.
- Exact SHA: `b4943934e052d09c5d3c9f58926c990f344ebbab`.
- Android job ID: `141270884034`.
- Android job conclusion: SUCCESS.
- Frontend tests and Android asset build: passed.
- Packaged WebView CSP validation: passed.
- Configured HTTPS API-origin validation and rejection of insecure remote origins: passed.
- Android unit tests: 12 passed, 0 failures, 0 errors, 0 skipped.
- APK assemble and Android lint: passed.
- Android 15 emulator install/launch: passed.
- MapLibre WebView smoke: `status=ready`; MapLibre loaded; canvas and style loaded; one vector source and vector tiles loaded; four markers; three interactions; selected fixture `ci-map-fixture-addis`; empty runtime error; no main-frame error, renderer loss or fatal exception.
- OSV scanner: scanned 348 packages across Android runtime, compile, test, Gradle build-tool and frontend lockfile inputs; log reports “No issues found”.
- Generated Gradle verification metadata writeback job: SKIPPED; no branch mutation from that job.

### Artifact evidence
- Android WebView smoke artifact ID `15301605599`; SHA-256 `d0caed34fd71b27e31cdaafc504270e36ff2d3449c6ee852a3787172b3a7aa51`.
- Debug APK artifact ID `15300991507`; SHA-256 `2a4d22697d2374ce0633b3e0a942a802c195a89f71eec5838ffc1505a6dbbe8b`.
- OSV SARIF artifact ID `15301431744`; SHA-256 `a4b94c5385722643fa70507c70daf9e16c165e20f35fba1b5c155cb979d7c1c7`.
- Android lint report artifact ID `15301665357`; SHA-256 `3508814c892525baf6eec672df821d0aa931b437ad912cf86c4794d0b7317020`.

## 3. Subsystem disposition

| Subsystem | Evidence | Status |
|---|---|---|
| Backend compile/lint/tests | Run #889, 112 passed | PASS |
| PostgreSQL migrations | Empty upgrade, parity, downgrade/re-upgrade | PASS |
| Backend image | Production API container built | PASS — CI only |
| API session/CORS/CSRF | CI-local HTTPS smoke | PASS — CI-local boundary only |
| Android frontend packaging | Frontend tests/build | PASS |
| WebView CSP/API origin | Automated validation | PASS |
| Android unit tests | 12 passed | PASS |
| Android APK/lint | Build and lint | PASS |
| Android emulator launch | Android 15 emulator | PASS |
| MapLibre runtime | Synthetic Addis fixture, 4 markers/3 interactions | PASS — emulator synthetic fixture only |
| Dependency scan | 348 packages; no issues reported | PASS — scanned inputs only |
| Physical device | No device evidence in these runs | NOT RUN |
| External hosted API | No external host in CI smoke | NOT VERIFIED |
| Real route geometry/operator provenance | Not established by emulator fixture | NOT VERIFIED |
| Full geolocation lifecycle on device | CI unit test only; no physical device matrix | PARTIAL |
| Independent security review | Not performed | NOT RUN |
| Production readiness/deployment | Infrastructure and operational evidence incomplete | NOT READY / NOT AUTHORIZED |

## 4. Updated PR description and governance

The PR #43 description was corrected to identify:
- current head `b4943934...`;
- current exact backend and Android workflow run IDs;
- exact job-level outcomes;
- smoke artifact and APK digests;
- OSV scan result;
- remaining external-host, physical-device, route provenance and security gates.

PR #43 remains open/draft/unmerged. No merge, production credential use, production migration, real passenger data, payment activation or live tracking is authorized.

## 5. A2 closure impact

This evidence satisfies the MN-012 item requiring current exact-head PR #43 backend/Android CI evidence for the tested subsystems. It narrows, but does not eliminate, the broader PR #43 acceptance blocker.

Still outstanding:
1. Physical Android device acceptance and intended device/version evidence.
2. Externally hosted non-production API origin with end-to-end Android CORS/cookie/CSRF and passenger journey.
3. Full geolocation permission concurrency, denial, revocation and navigation lifecycle matrix.
4. Operator-sourced route/stop geometry, licensing and provenance.
5. Independent security review immediately before deployment.
6. Full three-stream integrated migration graph and D3=C hybrid registry.
7. Cargo D01–D14 Legal/DPO/Owner evidence and explicit Owner A2 closure.

## 6. Final disposition

- PR #43 backend and Android exact-head CI: **PASS** at `b4943934...`.
- PR #43 current branch: **OPEN / DRAFT / UNMERGED**.
- PR #43 subsystem acceptance: **PARTIAL**; specific CI-tested subsystems pass, external and physical-device gates remain.
- A2: **PARTIAL / NOT CLOSED**.
- A3 integration, PR merge, production activation and A5 deployment: **NOT AUTHORIZED**.
