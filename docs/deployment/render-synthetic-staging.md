# Render synthetic staging deployment

## Purpose and safety boundary

This configuration is for an isolated, synthetic-data-only staging environment. It is not a production deployment configuration and does not authorize public launch, real passenger/operator records, identity documents, live dispatch, payment collection, ticket issuance, boarding, or operational use.

The application rejects `APP_ENV=production` and rejects `SYNTHETIC_DATA_ONLY=false`. Staging accepts only a Render PostgreSQL endpoint, the database name `maalenex_staging`, TLS-required database connections, explicit HTTPS CORS origins, and secure cookies.

## Hosting split

- Keep the static web frontend on the existing PHP/MySQL-only Plesk hosting.
- Host the FastAPI API as a separate Render Docker web service.
- Create a separate Render PostgreSQL database for staging and enable the PostGIS extension on the staging database through the reviewed staging setup process.
- Place the API and database in the same Render region and use the database's internal connection URL where possible. The staging validator accepts Render's internal `dpg-...` hostname and external `*.render.com` hostname; both must set `sslmode=require`.
- Do not point this service at a Plesk MySQL database or any production database.
- Configure the Android staging build with the public HTTPS URL of this API and keep the production API origin unset until separately approved.

## Render Blueprint

The root `render.yaml` defines only the API web service. It deliberately does not create a database resource. The Render PostgreSQL database must be created separately and must be dedicated to MaaleNex staging. This prevents an accidental blueprint sync from creating or replacing a database resource.

The free web-service plan may sleep when idle. That is acceptable for initial smoke testing, not for production service-level objectives. Review current Render plan limits and costs in the Render dashboard before provisioning any resource.

## Required environment variables

Set these in the Render service environment. Do not commit credentials or real origins.

| Variable | Required staging value |
| --- | --- |
| `APP_ENV` | `staging` |
| `APP_NAME` | `MaaleNex Moto Staging` |
| `API_PREFIX` | `/api/v1` |
| `SYNTHETIC_DATA_ONLY` | `true` |
| `SECURE_COOKIES` | `true` |
| `DATABASE_URL` | Render PostgreSQL URL for database `maalenex_staging`, using `sslmode=require` |
| `CORS_ORIGINS` | Comma-separated exact HTTPS origins for the deployed staging frontend; no wildcard |

Render PostgreSQL connection URL shape:

```text
postgresql+psycopg://USER:PASSWORD@RENDER_INTERNAL_OR_EXTERNAL_HOST:5432/maalenex_staging?sslmode=require
```

For the Render API service in the same region as its staging database, prefer the internal connection URL to keep traffic on Render's private network. Render's internal URL can also use `sslmode=require`; external connections require TLS. Store the full URL as a Render secret/environment variable, never in source control or client-side frontend variables.

## Deploy and verify

1. Create a new, dedicated Render PostgreSQL instance named for staging; set its database name to `maalenex_staging`. Do not reuse `south-omo-market-api-test-f1lj` or any other application database.
2. Enable the PostGIS extension on the staging database only after checking the current Alembic migration chain and extension requirements.
3. Create the Render web service from this repository and the root `render.yaml`; inspect the blueprint diff before applying it.
4. Set all required environment variables and the exact staging frontend origin.
5. Deploy the API. The staging start command applies Alembic migrations to the dedicated `maalenex_staging` database and starts Uvicorn. This automatic migration behavior is for synthetic staging only; it must not be copied to production.
6. Verify `GET /` reports `environment=staging`, `status=staging`, and `synthetic_data_only=true`.
7. Verify `GET /api/v1/health` returns `mode=synthetic-staging`.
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
