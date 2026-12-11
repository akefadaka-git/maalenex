# Render synthetic staging deployment

## Purpose and safety boundary

This configuration is for an isolated, synthetic-data-only staging environment. It is not a production deployment configuration and does not authorize public launch, real passenger/operator records, identity documents, live dispatch, payment collection, ticket issuance, boarding, or operational use.

The application rejects `APP_ENV=production` and rejects `SYNTHETIC_DATA_ONLY=false`. Staging accepts only a Render PostgreSQL endpoint, the database names `maalenex_staging` or `maalenex_staging_db`, TLS-required database connections, explicit HTTPS CORS origins, and secure cookies.

## Hosting split

- Keep the static web frontend on the existing PHP/MySQL-only Plesk hosting.
- Host the FastAPI API as a separate Render Docker web service.
- Use a separate Render PostgreSQL database dedicated to MaaleNex staging, with PostGIS enabled through the reviewed staging setup process.
- Place the API and database in the same Render region and use the database's internal connection URL where possible. The staging validator accepts Render's internal `dpg-...` hostname and external `*.render.com` hostname; both must set `sslmode=require`.
- Do not point this service at a Plesk MySQL database or any production database.
- Configure the Android staging build with the public HTTPS URL of this API and keep the production API origin unset until separately approved.

## Existing Render resource inventory (checked 11 December 2026)

The workspace already contains the following isolated staging resources. Do not create duplicate resources:

- Web service: `maalenex-api-staging`, Oregon, Free plan, repository `akefadaka-git/maalenex`, branch `feat/maalenex-render-staging`; auto-deploy is disabled.
- PostgreSQL: `maalenex-staging-db`, PostgreSQL 16, Oregon, Free plan; database name `maalenex_staging_db`; current free-instance expiry is 8 January 2027.
- The API service is not operationally accepted. Its previous deployment built successfully but exited with status 127 because Render's Docker command override nested shell quoting incorrectly.
- The service currently has no configured `DATABASE_URL` or `CORS_ORIGINS` environment keys, and its live health-check path is unset. The service currently exposes its Render subdomain and has a broad inbound IP allowlist; review ingress restrictions before using it for any non-synthetic data.
- The database's external IP allowlist is empty. A read-only external database query was therefore blocked. Do not broaden the database allowlist merely to make an external diagnostic succeed; use the same-region private connection from the staging service or an explicitly approved temporary access procedure.

The code fix places the migration/start command in the Docker image's exec-form `CMD` and removes the broken Render `dockerCommand` override. The Blueprint declares `/api/v1/health` as its health-check path. The live service must be reconciled with that configuration before it can be considered healthy.

## Render Blueprint

The root `render.yaml` defines only the API web service. It deliberately does not create a database resource. The existing Render PostgreSQL database remains a separately managed resource and must remain dedicated to MaaleNex staging.

The free web-service plan may sleep when idle. The free PostgreSQL instance has a scheduled expiry; confirm its retention/renewal or replacement plan before relying on it for persistent staging evidence. This is not suitable for production service-level objectives.

## Required environment variables

Set these in the Render service environment. Do not commit credentials or real origins.

| Variable | Required staging value |
| --- | --- |
| `APP_ENV` | `staging` |
| `APP_NAME` | `MaaleNex Moto Staging` |
| `API_PREFIX` | `/api/v1` |
| `SYNTHETIC_DATA_ONLY` | `true` |
| `SECURE_COOKIES` | `true` |
| `DATABASE_URL` | Internal Render PostgreSQL URL for the existing database `maalenex_staging_db` (or a separately approved replacement), using `sslmode=require` |
| `CORS_ORIGINS` | Comma-separated exact HTTPS origins for the deployed staging frontend; no wildcard |

Render PostgreSQL connection URL shape:

```text
postgresql+psycopg://USER:PASSWORD@RENDER_INTERNAL_OR_EXTERNAL_HOST:5432/maalenex_staging_db?sslmode=require
```

For the Render API service in the same region as its staging database, prefer the internal connection URL to keep traffic on Render's private network. Render's internal URL can also use `sslmode=require`; external connections require TLS. Store the full URL as a Render secret/environment variable, never in source control or client-side frontend variables. Never paste database credentials into chat.

## Deploy and verify

1. Reconcile the existing API service with the root `render.yaml`; inspect the proposed Blueprint diff before applying it. Do not create a duplicate service or database.
2. Set `DATABASE_URL` and `CORS_ORIGINS` in the Render service environment using the Render Dashboard or an approved secret-management path. Keep all other existing variables.
3. Confirm PostGIS is installed on the staging database and record its version. The database must be reachable over Render's private network from the API service.
4. Validate the migration principal's role-creation and membership capabilities before starting the application migration chain. Migration `0028_mitp_runtime_security` must not be weakened to bypass a managed-provider privilege failure.
5. Deploy the API only after the environment keys and migration-principal preflight are confirmed. The Docker image's start command applies Alembic migrations to the dedicated synthetic staging database and then starts Uvicorn. This automatic migration behavior is for synthetic staging only; it must not be copied to production.
6. Verify `GET /` reports `environment=staging`, `status=staging`, and `synthetic_data_only=true`.
7. Verify `GET /api/v1/health` returns `mode=synthetic-staging` and the Render health check becomes healthy.
8. Verify an HTTPS browser session receives both staff cookies with the Secure attribute; confirm an unlisted Origin is rejected and a wildcard CORS value prevents startup.
9. Run backend integration tests and migration checks against the isolated staging database. Confirm PostGIS is available and Alembic has one head before exercising spatial endpoints.
10. Build a staging Android APK with the HTTPS Render API origin, then verify the app's login, trip discovery and synthetic reservation journeys on a real device or stable emulator.

## Rollback

For a failed staging release, roll the Render service back to the prior known-good deploy. Do not automatically downgrade the database. Database downgrade/restore decisions require review of the exact migration and synthetic staging data state. Production data and production database operations remain outside this workflow.

## Explicitly out of scope

- Production environment support or production secrets.
- Real passenger, operator, identity, or payment data.
- Plesk-hosted Python execution or MySQL conversion.
- Production database creation, migration, seeding, or deployment.
- DNS changes, custom-domain cutover, or public launch.
- Payment, ticket issuance, boarding, live dispatch, or offline boarding.
