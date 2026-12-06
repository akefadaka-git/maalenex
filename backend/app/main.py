from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db import model_registry  # noqa: F401
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.bookings import router as bookings_router
from app.routers.cargo import router as cargo_router
from app.routers.cargo_carrier_operations import router as cargo_carrier_operations_router
from app.routers.cargo_dispatch import router as cargo_dispatch_router
from app.routers.cargo_evidence_lifecycle import router as cargo_evidence_lifecycle_router
from app.routers.geo import public_router as geo_public_router
from app.routers.geo import router as geo_router
from app.routers.health import router as health_router
from app.routers.identity import router as identity_router
from app.routers.mitp import router as mitp_router
from app.routers.move import router as move_router
from app.routers.passenger_auth import router as passenger_auth_router
from app.routers.passenger_catalog import router as passenger_catalog_router
from app.routers.passenger_notifications import router as passenger_notifications_router
from app.routers.platform import router as platform_router

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Passenger and mobility API. Synthetic data only; real passenger data, "
        "payment, ticketing, boarding and live operations are disabled."
    ),
    openapi_url=f"{settings.api_prefix}/openapi.json",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)
app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(geo_router, prefix=settings.api_prefix)
app.include_router(geo_public_router, prefix=settings.api_prefix)
app.include_router(mitp_router, prefix=settings.api_prefix)
app.include_router(identity_router, prefix=settings.api_prefix)
app.include_router(platform_router, prefix=settings.api_prefix)
app.include_router(move_router, prefix=settings.api_prefix)
app.include_router(cargo_router, prefix=settings.api_prefix)
app.include_router(cargo_dispatch_router, prefix=settings.api_prefix)
app.include_router(cargo_carrier_operations_router, prefix=settings.api_prefix)
app.include_router(cargo_evidence_lifecycle_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(bookings_router, prefix=settings.api_prefix)
app.include_router(passenger_catalog_router, prefix=settings.api_prefix)
app.include_router(passenger_auth_router, prefix=settings.api_prefix)
app.include_router(passenger_notifications_router, prefix=settings.api_prefix)


@app.get("/", tags=["root"])
def root() -> dict[str, str | bool]:
    return {
        "name": settings.app_name,
        "environment": settings.app_env,
        "status": settings.app_env,
        "synthetic_data_only": settings.synthetic_data_only,
    }
