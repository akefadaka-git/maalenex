# Production-readiness evidence register

**Assessment date:** 2026-11-29  
**PR:** #43 — `feat/passenger-backend-connectivity-foundation`  
**Baseline implementation SHA assessed:** `4f3d436a193694a549fb58e677a6191e4788f0ff`  
**Current disposition:** A4 evidence reconciliation in progress; **A5 NO-GO**.

This register separates controls verified in source/CI from controls that require a real production environment. A passing synthetic CI run must never be represented as production deployment evidence.

## Closed at the code/CI layer

| Control | Evidence | Disposition |
|---|---|---|
| Production configuration guard | `backend/app/core/config.py`; `backend/tests/test_health.py` | **Verified in code/tests** — production requires secure cookies, remote PostgreSQL, credentials, `sslmode=verify-full`, provider CA path, and exact HTTPS CORS origins. |
| Development/test data boundary | `backend/app/core/config.py`; test configuration in backend workflow | **Verified in code/tests** — dev/test remains synthetic-only and local PostgreSQL. |
| API runtime hardening | `backend/Dockerfile`; `backend/app/main.py` | **Verified in source** — non-root image user, production Swagger/OpenAPI disabled, explicit forwarded-proxy allow-list setting. |
| Liveness/readiness split | `backend/app/routers/health.py`; `backend/tests/test_health.py` | **Verified in tests** — liveness is DB-independent; readiness performs `SELECT 1` and fails closed with 503. |
| Migration repeatability | Backend run #46238040609 | **Verified in CI** — clean upgrade, Alembic metadata parity, downgrade to base and re-upgrade. |
| Passenger HTTPS session path | Backend run #46238040609 | **Verified in synthetic CI** — exact-origin credentialed CORS, Secure/SameSite=None cookies, registration, CSRF-protected profile update and authenticated session retrieval. |
| Android MapLibre transport | Android run #46238040762 | **Verified in emulator CI** — CSP worker permitted at exact pinned origin, style/vector tiles loaded, four markers rendered, marker selection and zoom passed. |
| S3 adapter synthetic path | Backend run #46238040609; `backend/tests/test_fleet_object_storage_s3.py` | **Verified against ephemeral local S3-compatible service** — presigned upload and object verification. This is not live R2 validation. |

## Open — requires production infrastructure or operator evidence

| Gap | What is missing | Closure evidence required | Current control |
|---|---|---|---|
| Hosting, DNS and HTTPS API origin | No verified live host, DNS, TLS certificate or deployed API origin is recorded in the deployment guide. | Provider/service identity, DNS resolution, certificate chain and externally reachable HTTPS health/readiness evidence. | **Open — no live endpoint evidence.** |
| Production PostgreSQL | No provisioned production database, provider CA bundle or production credential evidence. | Secret-safe configuration attestation, TLS hostname/CA verification from deployed service, migration result and database readiness. Never publish credentials. | **Open — CI uses isolated test PostgreSQL.** |
| Backup and restore / DR | No backup schedule, retention, encryption/access policy, recovery objectives or witnessed restore. | Backup configuration evidence plus a restore exercise with timestamp, duration, integrity checks and recorded RPO/RTO. | **Open — no restore evidence.** |
| Monitoring and alerting | No production metrics/log pipeline, alert routing, retention policy or alert test is evidenced. | Service/database/scheduler dashboards, actionable alert delivery test, redaction/retention settings and on-call escalation record. | **Open — health endpoints alone are insufficient.** |
| Trusted reverse proxy | Provider proxy source ranges are unknown; example config still uses loopback placeholder. | Provider-documented proxy IP ranges, exact `FORWARDED_ALLOW_IPS` configuration and deployed header/client-IP validation. | **Open — placeholder only.** |
| Public API abuse controls | Durable per-IP guest challenge counters are described, but comprehensive throttling for registration, login, recovery and all public write routes, edge throttling and DDoS controls are not evidenced. | Route-by-route rate-limit matrix, boundary tests (including distributed/concurrent attempts), edge policy and observed 429/abuse alert evidence. | **Partially covered — guest challenge control documented; global coverage unverified.** |
| Object-storage production activation (conditional) | R2 is disabled by default; no private production bucket, credentials, CORS policy, retention/lifecycle or malware quarantine evidence. | If enabled: private bucket proof, exact app-origin CORS test, scoped credential policy, lifecycle/retention, access logging and malware scanning/quarantine test. Otherwise retain `OBJECT_STORAGE_ENABLED=false`. | **Open / safely disabled.** |
| Real passenger end-to-end | No deployed API and Android package built with its real API origin have been exercised together. | Exact-release Android package + deployed API registration/login/session/CSRF/catalog/booking/recovery test report. | **Open — emulator uses CI fixtures.** |
| Data governance and privacy | Production data classification, retention/deletion, legal/privacy assessment and operator agreements are not evidenced. | Approved policy set and documented authority for each real-data processing purpose. | **Open.** |
| Independent security review | Mandatory reviewer report against exact release candidate not yet evidenced. | Qualified independent report, reviewer credentials, reviewed SHA, findings and formal dispositions. Schedule only at the pre-deployment gate, not during A2–A4. | **Open — pre-deployment gate.** |
| Payments | Merchant onboarding, official payment credentials, callback authenticity and settlement reconciliation are not evidenced. | Separate payment activation approval and end-to-end signed callback/reconciliation evidence. | **Disabled — must remain disabled.** |

## Required sequencing

1. Keep synthetic-only development/test and keep production secrets out of GitHub source, PR comments and CI logs.
2. Obtain Owner-approved hosting/database selection and provision the production environment without routing live passenger traffic.
3. Complete secret-safe configuration, backup/restore, monitoring, trusted-proxy and abuse-control evidence.
4. If fleet evidence storage is needed, complete its conditional private-bucket, CORS, retention and malware-scanning controls before enabling it.
5. Run end-to-end passenger tests against the actual deployed HTTPS API and the package configured with that exact origin.
6. Immediately before any proposed deployment, conduct the independent security review against the exact release candidate and present all findings to the Owner.
7. Obtain separate explicit A5 authorization. CI success, this register, and PR mergeability do not authorize deployment.

## Current exact-head CI evidence

- [Android #46238040762](https://github.com/akefadaka-git/maalenex/actions/runs/46238040762) — success at baseline SHA `4f3d436a193694a549fb58e677a6191e4788f0ff`.
- [Backend #46238040609](https://github.com/akefadaka-git/maalenex/actions/runs/46238040609) — success at baseline SHA `4f3d436a193694a549fb58e677a6191e4788f0ff`; 112 passed, one Starlette/httpx deprecation warning.

Any later commit must receive its own exact-SHA verification before its CI state is described as passing.
