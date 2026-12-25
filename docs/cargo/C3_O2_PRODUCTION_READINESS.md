# C3 O2 Production-Readiness Package (PR #68)

**Disposition: NO-GO for production deployment.** This document is a controlled readiness and staging-validation runbook, not deployment authorization. PR #68 must remain draft and unmerged. Do not run migrations, assign roles, change production configuration, or access production databases under this package.

- PR: https://github.com/akefadaka-git/maalenex/pull/68
- O2 verification baseline: `98a697f71eed20eaa50e8e5f7a5169a4666c78c4`
- Accepted O1 parent: `fdc39a741b5c620ee99fd449a5cb1d244679c067`
- O2 migrations: `0033_cargo_recovery_read_permission`, `0034_cargo_recovery_rate`, `0035_cargo_recovery_auditor_role`

## 1. Readiness decision and hard environment boundary

The current `backend/app/core/config.py` explicitly permits only `development`, `test`, and `staging`; any other `APP_ENV` raises a validation error. It also requires `SYNTHETIC_DATA_ONLY=true` in every supported environment. Consequently, the current application cannot start in a production environment and is not production-deployable. This is a deliberate repository safety boundary, not a setting to bypass.

The current staging configuration is also intentionally constrained:
- PostgreSQL/psycopg only.
- Staging database host must be a Render PostgreSQL endpoint (external `.render.com` or the configured internal `dpg-...` hostname).
- Database name must be `maalenex_staging` or `maalenex_staging_db`.
- Connection URL must set `sslmode=require` and include credentials supplied through secrets.
- CORS origins must be explicit HTTPS origins.
- `SECURE_COOKIES=true` is mandatory.
- `SYNTHETIC_DATA_ONLY=true` remains mandatory.

Do not repurpose the staging allowance as production. A separately authorized production-hardening phase must first design and test a production environment policy, data-handling controls, secrets management, deployment topology, backups, monitoring, and operational ownership. No production credential names or values are defined by this O2 package.

## 2. Least-privilege auditor assignment procedure

### 2.1 What the migrations do

Revision 0033 registers `cargo.recovery.read`; it does not grant the permission. Revision 0035 creates the dedicated role `organization_cargo_auditor` and grants it exactly that one permission. Neither migration creates a user assignment or organization assignment.

The role is organization-scoped through `access_role_assignments.organization_id`. The API additionally requires:
- active staff user;
- approved target organization;
- active, non-revoked membership in that organization;
- non-revoked role assignment for that same organization; and
- the `cargo.recovery.read` permission.

### 2.2 Eligibility and approval

For any future authorized staging or production-like exercise:
1. Identify one named staff account by immutable `staff_users.id`; do not select by display name alone.
2. Confirm the account is active and its credential/session lifecycle is managed under the existing identity policy.
3. Identify one approved organization by immutable `organizations.id`.
4. Confirm an active, non-revoked `organization_memberships` row exists for that exact user and organization.
5. Obtain explicit owner approval for the user, organization, purpose, and time-bounded access window. Keep the approval record outside application secrets and do not put personal data in Git.
6. Confirm the role contains only `cargo.recovery.read`; do not add broad administrative, write, recovery, storage, or provider permissions.
7. Assign the role only to that user and organization. Never create a platform-wide assignment (`organization_id IS NULL`) for this permission.
8. Record the assignment ID, approver, operator, organization, user, timestamp, and intended expiry/review date in the authorized change record.

### 2.3 Pre-assignment inspection (read-only SQL)

Run only against an explicitly authorized isolated staging database after its migrations have been separately approved. Substitute UUID literals from the approved change record; do not use names or broad wildcard selection.

```sql
-- Verify the exact active staff principal.
SELECT id, status
FROM staff_users
WHERE id = '<approved-user-uuid>';

-- Verify the exact approved organization.
SELECT id, status
FROM organizations
WHERE id = '<approved-organization-uuid>';

-- Verify active membership for this exact pair.
SELECT id, membership_status, revoked_at
FROM organization_memberships
WHERE user_id = '<approved-user-uuid>'
  AND organization_id = '<approved-organization-uuid>';

-- Verify the dedicated role and its complete permission set.
SELECT r.code AS role_code, p.code AS permission_code
FROM access_roles r
JOIN access_role_permissions rp ON rp.role_id = r.id
JOIN access_permissions p ON p.id = rp.permission_id
WHERE r.code = 'organization_cargo_auditor'
ORDER BY p.code;

-- Confirm no pre-existing active assignment for this pair.
SELECT id, revoked_at
FROM access_role_assignments
WHERE user_id = '<approved-user-uuid>'
  AND organization_id = '<approved-organization-uuid>'
  AND role_id = (
      SELECT id FROM access_roles
      WHERE code = 'organization_cargo_auditor'
  );
```

Expected: exactly one active user, one approved organization, at least one active membership for the pair, and exactly one role permission row: `cargo.recovery.read`. Investigate duplicates or unexpected grants; do not proceed on ambiguous results.

### 2.4 Assignment change

There is deliberately no automatic assignment migration or self-service assignment endpoint in O2. The assignment must be a separately approved administrative change. Use the application's established administrative workflow if one exists and is approved for this purpose. If a controlled SQL change is explicitly authorized, execute it in a transaction, with the exact UUIDs reviewed by a second query before commit:

```sql
BEGIN;

-- Re-check exact user, organization, membership, role and permission
-- predicates from section 2.3 inside this transaction.

INSERT INTO access_role_assignments
    (id, user_id, role_id, organization_id, assigned_by, assigned_at, revoked_at)
SELECT
    gen_random_uuid(),
    '<approved-user-uuid>',
    r.id,
    '<approved-organization-uuid>',
    '<approver-staff-user-uuid>',
    now(),
    NULL
FROM access_roles r
WHERE r.code = 'organization_cargo_auditor'
  AND EXISTS (
      SELECT 1 FROM staff_users u
      WHERE u.id = '<approved-user-uuid>' AND u.status = 'active'
  )
  AND EXISTS (
      SELECT 1 FROM organizations o
      WHERE o.id = '<approved-organization-uuid>' AND o.status = 'approved'
  )
  AND EXISTS (
      SELECT 1 FROM organization_memberships m
      WHERE m.user_id = '<approved-user-uuid>'
        AND m.organization_id = '<approved-organization-uuid>'
        AND m.membership_status = 'active'
        AND m.revoked_at IS NULL
  )
  AND EXISTS (
      SELECT 1
      FROM access_role_permissions rp
      JOIN access_permissions p ON p.id = rp.permission_id
      WHERE rp.role_id = r.id AND p.code = 'cargo.recovery.read'
  )
  AND NOT EXISTS (
      SELECT 1 FROM access_role_assignments a
      WHERE a.user_id = '<approved-user-uuid>'
        AND a.organization_id = '<approved-organization-uuid>'
        AND a.role_id = r.id
        AND a.revoked_at IS NULL
  );

-- Inspect the inserted row and all predicates before deciding to COMMIT.
-- ROLLBACK if the inserted row count is not exactly one or any predicate fails.
COMMIT;
```

This SQL is a reviewed operational template, not an instruction to execute now. Confirm PostgreSQL's `gen_random_uuid()` availability in the target version before any separately authorized use; otherwise generate the UUID through the approved application-side mechanism. Never substitute a different schema or bypass foreign-key/authorization constraints.

### 2.5 Revocation

Revoke the exact assignment by setting `revoked_at`, preserving the audit trail:

```sql
UPDATE access_role_assignments
SET revoked_at = now()
WHERE id = '<approved-assignment-uuid>'
  AND revoked_at IS NULL;
```

Then verify the row is revoked and that the same user's API request is denied. Also revoke/expire the user's staff sessions through the established identity process if the access incident or policy requires it. Revoking membership or the role assignment must deny subsequent API access; do not delete the user or organization to remove this permission.

## 3. Migration execution and rollback plan

### 3.1 Included schema changes

| Revision | Change | Operational effect |
|---|---|---|
| 0033 | Register `cargo.recovery.read` | Adds one permission row if absent |
| 0034 | Create `api_rate_limit_buckets` | Adds hashed-scope fixed-window counters |
| 0035 | Create `organization_cargo_auditor` role and one permission grant | Adds role and role-permission rows; no user assignments |

No recovery or audit-event schema is changed. The rate-limit table stores a SHA-256 scope key derived from user, organization, and endpoint, not raw user/organization IDs.

### 3.2 Preconditions (future authorized isolated staging only)

- Confirm the exact code SHA and approved target branch.
- Confirm the database endpoint, database name, TLS requirement, and credentials belong to the isolated staging environment.
- Verify the application configuration passes the staging guard; do not weaken the guard.
- Confirm a recent restorable database backup/snapshot and a tested restore procedure.
- Capture current Alembic revision, database identity, migration history, and schema inventory.
- Ensure no competing migration or deployment is running.
- Review the migration diff and current schema. Stop if any revision is already partially applied or the database is not the intended isolated staging database.

### 3.3 Execution (not authorized by this document)

From `backend/`, with the isolated staging `DATABASE_URL` supplied securely in the process environment:

```bash
alembic current
alembic heads
alembic upgrade 0035_cargo_recovery_auditor_role
alembic current
```

Expected final revision: `0035_cargo_recovery_auditor_role`. Capture command output and confirm the database identity before and after. Never put the URL or credentials in shell history, CI logs, issue comments, or artifacts. Do not use a developer/local database URL against a remote host.

### 3.4 Rollback strategy

**Preferred rollback is application rollback, not schema downgrade.** If the API release must be backed out after migration:
1. Stop routing traffic to the O2 API version or restore the previous application image/commit using the approved deployment system.
2. Revoke any O2 role assignments by setting `revoked_at` on the exact assignment rows.
3. Keep the additive O2 schema in place while the prior application version runs; O1 does not depend on these O2 tables.
4. Preserve migration and access-change evidence. Investigate before attempting schema removal.

Alembic downgrade order is reverse dependency order: 0035, then 0034, then 0033. However:
- Revision 0035 refuses downgrade while **any** `access_role_assignments` row references `organization_cargo_auditor`, including revoked assignments. If a downgrade is separately approved, first preserve the access history and follow the organization's authorized retention procedure; do not silently delete assignment records to make downgrade pass.
- Revision 0033 refuses downgrade while any role-permission row still references `cargo.recovery.read`.
- Revision 0034 drops the rate-limit bucket table and its counters.
- Downgrading 0033 deletes the permission record; downgrading 0035 deletes the dedicated role and its permission link.

Do not run `alembic downgrade` as an emergency first response. If schema rollback is genuinely required, take a fresh backup, verify no active assignments or dependent references remain, obtain explicit authorization, and execute one revision at a time in reverse order while inspecting each result. A database restore is a separate, more destructive recovery action and requires its own approval.

## 4. Configuration verification matrix

| Setting / control | Required current staging value | Production status |
|---|---|---|
| `APP_ENV` | `staging` | Unsupported by current validator |
| `SYNTHETIC_DATA_ONLY` | `true` | Must not be disabled by bypass |
| `DATABASE_URL` | PostgreSQL psycopg URL; approved Render staging endpoint; staging DB name; credentials from secret store; `sslmode=require` | No production contract exists |
| `CORS_ORIGINS` | Explicit HTTPS origin list only; no wildcard | Must be separately designed |
| `SECURE_COOKIES` | `true` | Secure-cookie/proxy policy not production-validated |
| Staff session | Existing authenticated staff session; O2 auth validation does not touch `last_seen_at` | Session lifecycle and revocation need environment verification |
| Rate limit | 60 requests / 60 seconds per user + organization + endpoint | Requires PostgreSQL persistence and monitoring |
| Secrets | Inject via approved secret manager/runtime; never commit or print | Production secret-management integration not verified |
| Network | TLS to database; private/controlled app-to-DB path | Production network topology not defined |
| Observability | Capture 401/403/404/429/5xx, migration outcome, DB errors without tokens/raw event metadata | Production alerting/retention not defined |

Configuration inspection must be read-only until a separate staging change is authorized. The current `.env.example` is a local-development example, not a deployment template. Do not copy its development database URL into staging or production.

## 5. Staging smoke-test plan (no production use)

Run only after a separate explicit staging deployment and migration authorization. Use synthetic fixtures and dedicated test principals/organizations. Keep all tests read-only except the expected rate-limit bucket increments. Do not call provider/storage integrations or recovery mutation endpoints.

### 5.1 Preflight
- [ ] Confirm deployed commit SHA equals the approved O2 SHA.
- [ ] Confirm environment reports `staging`, synthetic-only mode is true, cookies are secure, CORS is explicit HTTPS, and DB is the isolated staging database.
- [ ] Confirm Alembic current revision is `0035_cargo_recovery_auditor_role`.
- [ ] Confirm health endpoint returns success and API version is expected.
- [ ] Confirm the role contains exactly one permission and no assignments were created by migration.

### 5.2 Authentication and authorization
- [ ] No session: both endpoints return 401.
- [ ] Expired/revoked session: both endpoints return 401.
- [ ] Inactive user: both endpoints deny access.
- [ ] Active user without permission: 403.
- [ ] User with role assignment but no active membership: 403.
- [ ] User with inactive/unapproved organization: 403.
- [ ] User with active membership, approved organization, and explicit scoped auditor assignment: authorized GET succeeds.
- [ ] Same user against a different organization: denied; no cross-tenant data is disclosed.
- [ ] Cross-tenant deletion-request ID and nonexistent ID return indistinguishable 404 responses.

### 5.3 Read-only and response bounds
- [ ] Snapshot endpoint returns only the requested organization's aggregates and bounded findings.
- [ ] History endpoint returns only the requested organization's safe-projected events and respects `window_days` and `max_events` bounds.
- [ ] Responses contain no raw identifiers or raw event metadata beyond the documented safe projection.
- [ ] Compare recovery-domain rows and audit-event rows before/after: no changes.
- [ ] Verify authentication did not update staff-session `last_seen_at`.
- [ ] Verify no provider, object-storage, worker, lease, retry, or recovery transition was invoked.

### 5.4 Rate limiting
- [ ] Use one dedicated synthetic user, one test organization, and one endpoint.
- [ ] Confirm up to 60 requests in the fixed window are allowed.
- [ ] Confirm the next request receives 429 and a valid `Retry-After`.
- [ ] Confirm another user, organization, or endpoint has an independent bucket.
- [ ] Confirm the counter is persisted only in `api_rate_limit_buckets`; no audit/recovery records are created.
- [ ] Use a disposable isolated staging database or clean up only test-scoped rate-limit rows under an approved test cleanup procedure. Never run a 61-request limit test against production.

### 5.5 Operational checks
- [ ] Confirm API logs do not contain session tokens, credentials, raw audit metadata, or full scope identifiers.
- [ ] Confirm 401/403/404/429/5xx are distinguishable in metrics without leaking tenant data.
- [ ] Confirm database unavailability fails closed (no unscoped fallback or data exposure).
- [ ] Confirm rollback drill is limited to application rollback; do not downgrade schema unless separately authorized.
- [ ] Record test timestamp, environment, commit SHA, sanitized results, and operator.

## 6. Go/no-go gates

Production remains **NO-GO** until all of the following are completed in a separately authorized phase:
1. A production runtime policy is designed and implemented; the current validator rejects `APP_ENV=production`.
2. Production data handling and the synthetic-only restriction are deliberately resolved through an approved architecture and security change—not a runtime bypass.
3. Production database topology, credentials, backups/PITR, restore drills, TLS, network restrictions, and migration ownership are specified and tested.
4. Production secret injection, session/cookie/proxy behavior, CORS, rate-limit monitoring, alerting, log redaction, and incident response are verified.
5. Role assignment and revocation are integrated into a controlled administrative process with auditable approvals.
6. Isolated staging migration and smoke tests pass at the exact release SHA.
7. PR #68 receives the separately required readiness/merge authorization.

## 7. Current authorization boundary

This package only documents procedures and acceptance criteria. It does **not** authorize:
- applying migrations to any database;
- creating or revoking role assignments;
- changing environment variables or secrets;
- deploying to staging or production;
- merging PR #68 or converting it from draft;
- provider/storage calls, recovery mutations, workers, retries, or production data access.

Keep PR #68 draft and unmerged. Keep production untouched. O1 remains the accepted baseline and is not modified by this package.
