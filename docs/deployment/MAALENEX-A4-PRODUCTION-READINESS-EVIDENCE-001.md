# MAALENEX A4 — Production Readiness Evidence and Closure Plan

**Status:** OPEN — production NO-GO  
**Repository:** `akefadaka-git/maalenex`  
**Branch:** `feat/maalenex-render-staging`  
**Baseline reviewed:** `406859945de7750f31d7bb86850ecb091e702efb`  
**Purpose:** Separate repository/CI evidence from proof that can only be collected from the actual managed runtime, approved data sources, and production trust configuration.

## 1. Release boundary

The current Render configuration is synthetic staging only. It rejects production mode, requires synthetic-only operation, expects a dedicated Render PostgreSQL database named `maalenex_staging`, and intentionally does not provision a database in `render.yaml`. No production database, DNS, Plesk, live service, or production secret was accessed or changed during this review.

Passing CI, a Docker build, a migration against disposable PostGIS, or a synthetic test is not evidence that a production environment is provisioned or safe.

## 2. Gate register

| Gate | Repository evidence | Current disposition | Evidence required to close |
| --- | --- | --- | --- |
| A4-DB — Managed PostgreSQL role and privilege compatibility | Migration `0028_mitp_runtime_security` creates non-login capability roles, applies least-privilege grants, and grants the migration connection role membership with `SET TRUE`. CI verifies migration behavior on disposable PostGIS. | OPEN — managed-provider privileges not established | Against a dedicated, disposable Render staging database, record PostgreSQL version; `current_user` and `session_user`; role attributes; capability-role existence; membership options; whether the migration principal can create roles and grant memberships; successful `SET LOCAL ROLE` for each intended capability; and representative allowed/denied queries. Do not infer these facts from a local container. |
| A4-EDGE — Ingress, TLS, cookies and CORS | Settings enforce explicit HTTPS staging origins, secure cookies, a Render PostgreSQL endpoint and `sslmode=require`. Synthetic staging documentation specifies HTTPS cookie and origin-rejection checks. | PARTIAL — configuration checks exist; live edge behavior unverified | After an isolated staging service is explicitly provisioned, capture the deployed service origin, TLS certificate/hostname validation, HTTPS response headers, Secure attributes on session cookies, accepted exact CORS origin, rejected unlisted origin, rejected wildcard origin, and health response. Retain redacted request/response evidence and deployment identifier. |
| A4-GEO — Authoritative Maale geography and licensing | A3.8 provenance/licensing controls require verified sources, independent license review, license and attribution evidence before publication. | OPEN — source evidence absent | Identify each intended authoritative boundary, road and place dataset; record publisher, canonical source/version, collection date, checksum, coordinate reference system, license text/URI, attribution requirements, permitted derivative/publication uses, and written owner/legal approval. Complete independent license review and field/geometry validation before enabling publication. Synthetic fixtures cannot close this gate. |
| A4-IROKA — Production IROKA endpoint and trust | Provider reads only the sanitized `geo_public.iroka_evidence` view; schema validation constrains records to verified, public, non-synthetic and unexpired evidence. | OPEN — live trust relationship unverified | Obtain the approved production endpoint and owner; document authentication and trust-anchor/key rotation; verify TLS hostname and certificate chain; prove authentication and authorization; verify schema/version compatibility, freshness/expiry handling, revocation behavior, audit trail, and fail-closed behavior. Capture a redacted live integration test and named operational owner. |

## 3. Managed PostgreSQL validation protocol

Run this only on a dedicated synthetic staging database after an operator has provisioned it. Do not run it against production as part of this code/CI task.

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

## 5. Current CI evidence baseline

The A3 exact-SHA verification baseline is `406859945de7750f31d7bb86850ecb091e702efb`, including the recorded successful backend/PostGIS, frontend, security, Render staging-build and Android workflows. These results establish code/build/test evidence only; they do not close the operational gates above.

## 6. External references

- Render PostgreSQL credential management: https://render.com/docs/postgresql-credentials
- Render PostgreSQL creation and connection: https://render.com/docs/postgresql-creating-connecting
- PostgreSQL role creation and privilege requirements: https://www.postgresql.org/docs/current/sql-createrole.html
- PostgreSQL role membership: https://www.postgresql.org/docs/18/role-membership.html

## 7. Disposition

**A4 remains OPEN. A5 production deployment remains NO-GO.** No production deployment, migration, seeding, DNS change, Render provisioning, or PR merge is authorized by this evidence plan.
