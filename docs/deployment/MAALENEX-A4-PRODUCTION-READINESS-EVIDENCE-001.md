# MAALENEX A4 — Production Readiness Evidence and Closure Plan

**Status:** OPEN — production NO-GO  
**Repository:** `akefadaka-git/maalenex`  
**Branch:** `feat/maalenex-render-staging`  
**Candidate reviewed:** `bb3a0711e9b524d59ecb8c4c151593cc7a8f4d59` (Android CI repair; subsequent staging-startup repair is being validated)  
**Purpose:** Separate repository/CI evidence from proof that can only be collected from the actual managed runtime, approved data sources, and production trust configuration.

## 1. Release boundary and actual staging inventory

The Render workspace already contains an isolated API service named `maalenex-api-staging` and a separate PostgreSQL instance named `maalenex-staging-db`. The database is PostgreSQL 16, Free plan, with database name `maalenex_staging_db` and a currently reported expiry of 8 January 2027. The API service is configured for the MaaleNex staging branch with auto-deploy disabled.

The existing service is not operationally accepted. Its previous build succeeded, but deployment failed with exit status 127. The Render runtime log shows the configured command was treated as a single executable because of nested shell quoting. The Dockerfile now owns the migration/start command in its exec-form `CMD`, and the Blueprint no longer overrides it. This correction still requires exact-SHA CI and a controlled staging deploy.

The live service currently lacks the `DATABASE_URL` and `CORS_ORIGINS` environment keys, and its configured health-check path is empty. The Blueprint declares `/api/v1/health`. The database external IP allowlist is empty; an attempted read-only external query was blocked by that policy. No allowlist was widened. The required database URL and exact HTTPS frontend origin must be configured through the Render Dashboard or approved secret path; credentials must not be copied into chat or source control.

No production database, DNS, Plesk resource, production secret, or production endpoint was accessed or changed. The existing staging resources are not proof of production readiness.

Passing CI, a Docker build, a migration against disposable PostGIS, or a synthetic test is not evidence that a managed staging or production environment is operationally safe.

## 2. Gate register

| Gate | Repository evidence | Current disposition | Evidence required to close |
| --- | --- | --- | --- |
| A4-DB — Managed PostgreSQL role and privilege compatibility | Migration `0028_mitp_runtime_security` creates non-login capability roles, applies least-privilege grants, and grants the migration connection role membership with `SET TRUE`. CI verifies migration behavior on disposable PostGIS. | OPEN — managed-provider privileges not established; database access credentials are not configured on the API service | From the staging service's private network, record PostgreSQL version; `current_user` and `session_user`; role attributes; capability-role existence; membership options; whether the migration principal can create roles and grant memberships; successful `SET LOCAL ROLE` for each intended capability; and representative allowed/denied queries. Do not infer these facts from a local container. |
| A4-EDGE — Ingress, TLS, cookies and CORS | Settings enforce explicit HTTPS staging origins, secure cookies, a Render PostgreSQL endpoint and `sslmode=require`. Synthetic staging documentation specifies HTTPS cookie and origin-rejection checks. | OPEN — service startup failed; required environment keys and live health-check configuration are missing | After correcting service configuration, capture the deployed service origin, TLS certificate/hostname validation, HTTPS response headers, Secure attributes on session cookies, accepted exact CORS origin, rejected unlisted origin, rejected wildcard origin, and health response. Retain redacted request/response evidence and deployment identifier. |
| A4-GEO — Authoritative Maale geography and licensing | A3.8 provenance/licensing controls require verified sources, independent license review, license and attribution evidence before publication. | OPEN — source evidence absent | Identify each intended authoritative boundary, road and place dataset; record publisher, canonical source/version, collection date, checksum, coordinate reference system, license text/URI, attribution requirements, permitted derivative/publication uses, and written owner/legal approval. Complete independent license review and field/geometry validation before enabling publication. Synthetic fixtures cannot close this gate. |
| A4-IROKA — Production IROKA endpoint and trust | Provider reads only the sanitized `geo_public.iroka_evidence` view; schema validation constrains records to verified, public, non-synthetic and unexpired evidence. | OPEN — live trust relationship unverified | Obtain the approved production endpoint and owner; document authentication and trust-anchor/key rotation; verify TLS hostname and certificate chain; prove authentication and authorization; verify schema/version compatibility, freshness/expiry handling, revocation behavior, audit trail, and fail-closed behavior. Capture a redacted live integration test and named operational owner. |

## 3. Managed PostgreSQL validation protocol

Run this only on the dedicated synthetic staging database after the service has its internal connection URL configured. Do not run it against production as part of this code/CI task.

### 3.1 Read-only capability inventory

Capture the following values before attempting migrations:

```sql
SELECT version(), current_user, session_user;

SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin
FROM pg_roles
WHERE rolname IN (current_user, 'maalenex_geo_internal_reader',
  'maalenex_geo_device_reader', 'maalenex_geo_tenant_manager',
  'maalenex_geo_catalog_manager', 'maalenex_geo_audit_reader',
  'maalenex_geo_telemetry_ingester')
ORDER BY rolname;

SELECT member_role.rolname AS member,
       granted_role.rolname AS granted_role,
       membership.admin_option,
       membership.inherit_option,
       membership.set_option
FROM pg_auth_members AS membership
JOIN pg_roles AS member_role ON member_role.oid = membership.member
JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
WHERE member_role.rolname = current_user
ORDER BY granted_role.rolname;
```

If the server version does not expose a selected membership catalog column, use the catalog view documented for that server version and record the exact version. Do not silently omit the membership-option check.

### 3.2 Controlled migration and runtime tests

On the disposable staging database only:

1. Run the exact Alembic migration chain from the candidate SHA.
2. Record whether role creation and the membership grant in migration 0028 succeed under the actual connection principal.
3. Confirm all expected capability roles are `NOLOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, and `NOBYPASSRLS`.
4. Confirm membership has the intended `SET` option and does not grant `ADMIN`.
5. Exercise `SET LOCAL ROLE` for each role in a transaction and verify representative intended permissions and prohibited writes/reads.
6. Test rollback and clean re-upgrade on the disposable database.
7. Preserve sanitized logs, database version, migration revision, candidate SHA, and test outcome.

A failure is a release blocker. Do not weaken the least-privilege roles or add broad superuser privileges merely to make the migration pass. Any migration redesign requires a separately reviewed change and a new exact-SHA verification run.

## 4. Evidence and acceptance rules

- Every gate closure must name the exact candidate SHA, environment, test method, timestamp, operator/system, and retained evidence location.
- Secrets, connection strings, personal data, credentials and private keys must be redacted.
- A repository assertion or unit test may close a code-control subtask, but not a live-environment gate.
- A staging result may close only the corresponding staging acceptance item. It cannot establish production DNS, production TLS, production secrets, production role memberships, or production trust.
- Geographic publication remains disabled for any source without authoritative provenance and approved licensing evidence.
- IROKA consumption must fail closed when endpoint trust, evidence validity, or freshness cannot be established.
- No A4 gate is closed by this document itself.

## 5. Current CI evidence

At `bb3a0711e9b524d59ecb8c4c151593cc7a8f4d59`, exact-SHA Android verification passed: 13 unit tests, debug APK, Android 16/API 36 emulator boot, install/launch, packaged WebView load, and React root smoke. Backend, security, passenger, Cloudflare build, and Render synthetic staging-validation workflows also passed. The Render workflow used disposable PostGIS and built the Docker image; it did not connect to the managed Render database or deploy the live service.

These results establish code/build/test evidence only; they do not close the operational gates above. The staging-startup correction and its exact-SHA validation are subsequent work.

## 6. External references

- Render PostgreSQL credential management: https://render.com/docs/postgresql-credentials
- Render PostgreSQL creation and connection: https://render.com/docs/postgresql-creating-connecting
- PostgreSQL role creation and privilege requirements: https://www.postgresql.org/docs/current/sql-createrole.html
- PostgreSQL role membership: https://www.postgresql.org/docs/18/role-membership.html

## 7. Disposition

**A4 remains OPEN. A5 production deployment remains NO-GO.** Existing synthetic staging resources require controlled reconciliation and acceptance. No production deployment, migration, seeding, DNS change, or PR merge has been performed or authorized by this evidence plan.
