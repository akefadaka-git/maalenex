# Security baseline and production-readiness status

**Snapshot:** 2026-11-29  
**Repository state assessed:** PR #43 head `4f3d436a193694a549fb58e677a6191e4788f0ff`  
**Disposition:** Production deployment is not ready or authorized.

## Implemented controls evidenced in the repository

The project is no longer accurately described as a GET-only, unauthenticated prototype. The current codebase includes passenger and staff/operator authentication routes, role-scoped authorization, audit records, booking access challenges, wallet and booking APIs, and production configuration guards. These are implementation controls; they do not establish that a production environment has been provisioned or independently assessed.

The following controls are present and exercised by code-level tests or the exact-head CI workflows:

- Development and test environments enforce synthetic-only data and local PostgreSQL.
- Production configuration fails closed unless synthetic-only mode is disabled, secure cookies are enabled, PostgreSQL is remote and uses `sslmode=verify-full` with an explicit provider CA bundle, and CORS origins are exact HTTPS origins.
- Production disables interactive OpenAPI/Swagger routes.
- The API container runs as a non-root user and exposes separate liveness and database-backed readiness endpoints.
- The scheduler is designed as a separate worker, not one scheduler per API worker.
- Guest booking-access challenges have durable per-IP rate-limit storage; the operations runbook documents separate challenge-creation and verification budgets.
- Fleet evidence storage is disabled by default. The adapter restricts provider endpoints, organization/vehicle key scope, accepted PDF/JPEG/PNG signatures, upload size, and presigned URL lifetime. CI exercises a local S3-compatible synthetic service.
- Android WebView CSP is restrictive and the exact pinned MapLibre worker origin is allowed; exact-head Android emulator runtime validation passed.

## Open production-readiness requirements

The following are not closed by repository code or CI:

1. **Hosting and public endpoint:** select/provision the production host, verify the real HTTPS API origin and DNS/TLS, and record the actual deployed service identity.
2. **Production database:** provision the remote PostgreSQL service, install the provider CA bundle, supply credentials through the provider's secret manager, and verify production startup and database connectivity without exposing secrets.
3. **Backup and disaster recovery:** configure scheduled encrypted backups, retention, access controls, recovery objectives, and complete a witnessed restore test with recorded duration and integrity checks.
4. **Object storage (conditional):** if fleet evidence uploads will be enabled, provision a private bucket, exact-origin CORS, scoped credentials, retention/lifecycle policy, access logging, and malware scanning/quarantine. Until then keep storage disabled and do not upload real identity or compliance records.
5. **Monitoring and incident response:** configure service/database/worker health monitoring, actionable alerts, log retention and redaction, incident ownership, escalation, and a tested response runbook.
6. **Abuse protection:** verify rate limits for all public authentication, recovery, registration and write endpoints; the currently documented durable per-IP guest challenge limits do not prove global API rate limiting, edge throttling, or DDoS protection.
7. **Trusted proxy:** set `FORWARDED_ALLOW_IPS` to the hosting provider's exact proxy source ranges and validate client-IP/header handling in the deployed topology.
8. **Deployed end-to-end validation:** run passenger registration, login/session, CSRF, catalog, booking and recovery flows against the actual deployed HTTPS API and actual Android package configured with that origin.
9. **Data governance:** complete legal/privacy review, data classification, retention/deletion policy, operator agreements and approval for any real passenger or fleet evidence data.
10. **Independent security review:** perform the qualified independent review immediately before deployment against the exact release-candidate SHA, then resolve or formally disposition findings under Owner governance.
11. **Payments:** keep real-money payments disabled until merchant onboarding, official credentials, callback authenticity, settlement reconciliation and operational controls are separately verified.

## Exact-head CI evidence (development/test only)

At head `4f3d436a193694a549fb58e677a6191e4788f0ff`:

- [Android run #46238040762](https://github.com/akefadaka-git/maalenex/actions/runs/46238040762): success; emulator MapLibre runtime ready, vector tiles loaded, four markers rendered, selection and zoom passed, no CSP violation or fatal renderer error.
- [Backend run #46238040609](https://github.com/akefadaka-git/maalenex/actions/runs/46238040609): success; 112 tests passed, one Starlette/httpx deprecation warning, migrations and Alembic parity passed, downgrade/re-upgrade passed, HTTPS passenger registration/session/CSRF/CORS smoke passed.

CI success is evidence for the exact commit and test environment only. It is not evidence of live hosting, production credentials, backup/restore, monitoring, deployed API behavior, legal approval, or deployment authorization.

## Governance boundary

PR #43 remains draft and unmerged. No production deployment, migration, production credential use, real passenger-data processing, fleet evidence activation, or payment activation is authorized by this document. The independent security review is a pre-deployment gate, not an A2/A3/A4 development gate.
