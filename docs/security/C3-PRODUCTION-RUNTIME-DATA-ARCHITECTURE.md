# C3 production runtime and data-handling architecture

**Status:** architecture and code-hardening phase; production deployment is not authorized.  
**Remote validation boundary:** isolated staging only.  
**Baseline:** O1 accepted at `fdc39a741b5c620ee99fd449a5cb1d244679c067`; O2 implementation at `98a697f71eed20eaa50e8e5f7a5169a4666c78c4`; O2 readiness-package head at `b8c7e7e18cfb12d35f17450529f4212693b8ba57`.

## 1. Executive decision

The application may be configured to boot in a hardened **production-synthetic** runtime profile after the application changes in this phase are validated. This profile is not approval to process real passenger, identity, location, cargo, payment, or provider data. Synthetic-only mode remains mandatory. Production data activation is a separate gated phase requiring domain-by-domain evidence and authorization.

PR #68 remains open, draft, and unmerged. This work is stacked on its current head and must not alter O1 or O2 history. No production database, credentials, cloud resources, external providers, or storage services may be accessed by this phase.

## 2. Runtime environment contract

### Development and test
- Local PostgreSQL only, database `maalenex_dev`.
- Synthetic fixtures only.
- No production credentials or external provider credentials.

### Isolated staging
- Dedicated staging PostgreSQL endpoint and database (`maalenex_staging` or `maalenex_staging_db`).
- `sslmode=require`, explicit HTTPS CORS origins, secure cookies.
- Secrets injected by the staging platform; never committed or copied from production.
- Synthetic-only data; staging is the sole remote validation target.

### Production-synthetic
The code may accept `APP_ENV=production` only when all conditions hold:
- `SYNTHETIC_DATA_ONLY=true`; real-data activation remains impossible through this configuration.
- Remote PostgreSQL, separate database identity, credentials supplied as secrets, and `sslmode=verify-full`.
- Explicit HTTPS CORS origins and `SECURE_COOKIES=true`.
- Independently generated identity encryption and lookup keys, each at least 32 bytes; keys must differ.
- Test-token exposure disabled.
- Email delivery, object storage, cargo retention/deletion/orphan cleanup, scheduler, notification dispatcher, and all notification channels disabled.
- No local, development, or staging database target can be mistaken for production.

A successful configuration parse is not evidence that the production infrastructure exists, is correctly provisioned, or is ready for deployment. Production deployment remains a separate authorization.

## 3. Data classification and permitted processing

| Class | Examples | Required handling |
|---|---|---|
| Public | Published service/catalog content | Integrity, provenance, controlled publication |
| Internal | Operational configuration, non-sensitive status | Authenticated access where applicable |
| Confidential | Staff identities, organization membership, access grants, audit history | Least privilege, tenant isolation, access audit, retention controls |
| Restricted | Credentials, session/CSRF tokens, identity identifiers, device secrets, precise location, cargo evidence, payment/financial identifiers | Minimize collection, encrypt or hash by purpose, strict tenant boundary, no logs, explicit retention and deletion governance |

Until data activation is separately approved, production-synthetic must not ingest real records. Synthetic test fixtures must be clearly marked and must never be promoted into real tenant data.

## 4. Identity and cryptographic controls

- Passwords and opaque tokens remain one-way verifiers/digests; raw credentials must never be persisted.
- Identity lookup uses a keyed digest; reversible identifiers use authenticated encryption (AES-GCM in the current implementation).
- Encryption and lookup keys are independent, secret-managed, versioned, and backed up through a separately controlled recovery process.
- Rotation requires a documented dual-read/re-encryption or re-registration plan; never replace keys blindly.
- No key values in source, examples, logs, traces, exception messages, or CI artifacts.
- Session cookies require Secure in staging and production, HttpOnly, SameSite policy, CSRF protection for state-changing requests, bounded expiry, and revocation.
- Test-token exposure is forbidden in production.

## 5. Tenant isolation and authorization

- O2 recovery endpoints require authenticated staff context, active principal, approved organization, active membership, non-revoked organization-scoped role assignment, and `cargo.recovery.read`.
- Tenant predicates must remain in the data-access query, not only in route authorization.
- Cross-tenant resource identifiers must not reveal existence; return indistinguishable not-found responses.
- Role grants are explicit, organization-bound, time-attributed, and revocable; no implicit global grant.
- Before real-data activation, every tenant-owned domain needs a documented ownership key, authorization matrix, negative cross-tenant tests, and PostgreSQL RLS or an equivalently enforced database boundary where appropriate. O2's recovery tenant filters do not prove global tenant isolation for the entire application.
- Database application roles must not be superusers, owners of protected data tables, or have `BYPASSRLS`; migrations use a separately controlled role. Revoke unnecessary DDL and cross-schema privileges from runtime roles.

## 6. Audit and observability data

- Audit records are append-only and must contain event facts, not payload copies.
- Store stable event type, actor category/identifier, tenant, resource reference, action, outcome, reason code, request/correlation IDs, and a minimized metadata projection.
- Never store passwords, tokens, cookies, authorization headers, raw email/phone, identity numbers, precise location, raw evidence, object keys, or signed URLs in audit metadata.
- Redaction must recurse through mappings and collections, bound depth/size, and avoid stringifying unknown objects.
- Audit access is itself security-sensitive; tenant scope, least privilege, bounded history, and retention apply.
- Audit identifiers and hashed pseudonyms remain potentially linkable personal data; do not describe them as anonymized.
- Application logs should use allowlisted structured fields, correlation IDs, severity, and event codes. Do not log request bodies, authorization headers, cookies, query strings containing secrets, raw SQL parameters, or exception locals.
- Health/readiness endpoints disclose no secrets, database URLs, tenant data, or detailed dependency internals.

## 7. Storage, location, and external integrations

- Object storage, provider delivery, schedulers, cargo retention/deletion, and notification dispatch remain disabled in production-synthetic.
- Before enabling any integration: define data owner, processor/provider, region/residency, encryption, access policy, signed-URL TTL, malware/content validation where relevant, idempotency, retry budget, failure handling, deletion contract, and audit evidence.
- Evidence/object metadata must not leak storage keys or URLs through API responses, audit metadata, logs, or error messages.
- Precise location and device telemetry require purpose limitation, tenant binding, consent/legal basis, retention schedule, access logging, and explicit separation of operational use from public publication.
- No provider contract or live-call testing is part of this phase.

## 8. Retention, deletion, backup, and recovery

- Define per-domain retention schedules before collecting real data; distinguish primary records, audit records, derived indexes, backups, and provider copies.
- Legal holds and unresolved recovery/audit investigations suspend destructive expiry only through explicit policy.
- Deletion workflows must be idempotent, auditable, tenant-bound, and prove both primary and derived-data handling. Do not use cascade deletion as a substitute for a retention policy.
- Backups must be encrypted, access-restricted, isolated from runtime credentials, monitored, and periodically restore-tested in isolated staging.
- Backup retention and expiry must be documented; restore tests must verify tenant separation and key availability.
- No backup, restore, deletion, or retention operation is authorized against production in this phase.

## 9. Database and migration separation

- Runtime identity: non-owner, least-privilege application role.
- Migration identity: separately controlled role, used only during approved change windows.
- Staging must validate upgrade, rollback where safe, re-upgrade, schema ownership, grants, RLS policies, and application behavior.
- Production migrations require a reviewed migration plan, verified backup/restore, lock/downtime assessment, compatibility window, exact target revision, rollback strategy, and separate approval.
- Do not run destructive downgrades merely to reverse an application deployment; prefer application rollback when schema compatibility permits.

## 10. Deployment and operational controls

Before any production deployment is considered, separately prove:
1. Production infrastructure and network boundary are provisioned and isolated from staging.
2. TLS certificate and database hostname verification work end-to-end.
3. Secrets manager, key rotation, backup, and restore controls are operational.
4. Runtime/migration DB roles and grants are independently verified.
5. Tenant isolation tests cover every enabled data domain.
6. Audit redaction, log scrubbing, retention, deletion, and incident evidence are tested.
7. Monitoring covers error rate, latency, saturation, DB pool exhaustion, auth denials, rate limiting, audit write failures, backup freshness, and suspicious cross-tenant access.
8. Alert ownership, incident response, breach handling, and recovery runbooks exist.
9. A staging release of the exact candidate SHA passes smoke, security, migration, and rollback-compatibility tests.
10. Production deployment and data activation receive separate explicit authorization.

## 11. Staging-only validation plan

Run only against the isolated staging environment and synthetic fixtures:
- Config matrix: valid staging accepted; invalid DB host/name/SSL, wildcard or non-HTTPS CORS, insecure cookies, missing DB credentials rejected.
- Production-synthetic config unit tests: missing/weak/equal identity keys, local/staging DB names, missing `verify-full`, insecure cookies, wildcard CORS, test-token exposure, and any live side-effect flag must fail closed.
- Audit redaction tests: nested dict/list/tuple secrets, depth and collection bounds, long strings, unsupported object values.
- Identity tests: encryption/decryption, lookup digest separation, token non-persistence, session expiry/revocation, CSRF behavior, and key mismatch failure.
- Authorization tests: inactive/revoked principal, inactive membership, unapproved organization, missing permission, cross-tenant object access, and global-grant denial.
- Database tests: runtime role privileges, RLS enforcement for each enabled tenant-owned schema, no BYPASSRLS, no runtime DDL, and migration-role separation.
- Operational tests: no secrets in logs/traces/errors; fail-closed behavior on database outage; health/readiness payload minimization; connection pool exhaustion behavior.
- Verify no external provider, object-storage, notification, scheduler, or destructive retention call is made.

## 12. Current blockers and explicit no-go

This architecture does not establish production infrastructure, a production secrets manager, verified backup/restore, runtime DB grants, complete tenant RLS coverage, data-subject rights workflows, domain-specific retention schedules, centralized log scrubbing, incident response, or live-provider contracts. The application is still synthetic-only. These are genuine readiness blockers, not configuration values to bypass.

**Decision: NO-GO for production deployment and real-data activation.** Continue with isolated staging only. PR #68 remains draft/unmerged. No production DB, credentials, deployment, migration, role assignment, provider, storage, notification, or scheduler action is authorized by this document.
