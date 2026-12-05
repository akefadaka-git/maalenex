"""Tenant-scoped management and device-authenticated MITP telemetry routes."""
import secrets
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.domains.audit.service import record_event
from app.domains.geo.mitp_runtime import (
    TelemetryPayload,
    TelemetryRejected,
    encrypt_credential,
    ingest_telemetry,
)
from app.domains.geo.security import (
    GeoAuthorizationError,
    authorize_geo_tenant_context,
    require_geo_permission,
)
from app.domains.identity.service import StaffContext
from app.routers.auth import current_staff_context, require_csrf

router = APIRouter(prefix="/tracking", tags=["vehicle-tracking"])
StaffContextDep = Annotated[StaffContext, Depends(current_staff_context)]
DatabaseSession = Annotated[Session, Depends(get_db)]


class DeviceRegistration(BaseModel):
    device_identifier: str = Field(
        min_length=5,
        max_length=80,
        pattern=r"^SIM-[A-Za-z0-9._-]+$",
    )


class AssignmentRequest(BaseModel):
    vehicle_id: UUID


class DeviceStatusRequest(BaseModel):
    status: str = Field(pattern=r"^(suspended|revoked)$")


def _authorize(
    db: Session,
    context: StaffContext,
    organization_id: UUID,
    permission_code: str,
) -> None:
    try:
        authorize_geo_tenant_context(
            db,
            user_id=context.user.id,
            organization_id=organization_id,
            permission_code=permission_code,
        )
    except GeoAuthorizationError:
        db.rollback()
        raise HTTPException(
            status_code=403,
            detail="The requested tracking permission for this organization is required.",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Tenant-scoped tracking storage is unavailable.")


def _require_geo_permission(
    db: Session,
    context: StaffContext,
    organization_id: UUID,
    permission_code: str,
) -> None:
    try:
        require_geo_permission(
            db,
            user_id=context.user.id,
            organization_id=organization_id,
            permission_code=permission_code,
        )
    except GeoAuthorizationError:
        db.rollback()
        raise HTTPException(
            status_code=403,
            detail="The requested tracking permission for this organization is required.",
        )


def _audit(
    db: Session,
    context: StaffContext,
    organization_id: UUID,
    event_type: str,
    device_id: UUID,
    action: str,
    metadata: dict | None = None,
) -> None:
    db.execute(text("RESET ROLE"))
    record_event(
        db,
        event_type=event_type,
        actor_type="staff",
        actor_id=str(context.user.id),
        resource_type="geo_device",
        resource_id=str(device_id),
        action=action,
        outcome="success",
        organization_id=organization_id,
        metadata=metadata,
    )


def _require_encryption_key(db: Session) -> str:
    configured = settings.mitp_device_encryption_key
    if configured is None or not configured.get_secret_value():
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="MITP_DEVICE_ENCRYPTION_KEY must be configured before device credentials can be issued.",
        )
    key = configured.get_secret_value()
    try:
        encrypt_credential("validation-only-device-credential-000000", key)
    except ValueError:
        db.rollback()
        raise HTTPException(status_code=503, detail="MITP_DEVICE_ENCRYPTION_KEY is invalid.")
    return key


@router.get("/devices")
def list_devices(
    organization_id: UUID,
    response: Response,
    context: StaffContextDep,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Vary"] = "Cookie"
    _authorize(db, context, organization_id, "platform.tracking.read")
    rows = db.execute(text("""
        SELECT d.id, d.device_identifier, d.status, d.credential_version,
               d.last_sequence, d.last_seen_at, d.created_at,
               a.vehicle_id AS active_vehicle_id
        FROM geo.devices AS d
        LEFT JOIN geo.device_vehicle_assignments AS a
          ON a.device_id = d.id
         AND a.organization_id = d.organization_id
         AND a.unassigned_at IS NULL
        WHERE d.organization_id = :organization_id
        ORDER BY d.created_at DESC, d.id
        LIMIT :limit
    """), {"organization_id": organization_id, "limit": limit}).mappings().all()
    db.commit()
    return [
        {
            "id": str(row["id"]),
            "device_identifier": row["device_identifier"],
            "status": row["status"],
            "credential_version": row["credential_version"],
            "last_sequence": row["last_sequence"],
            "last_seen_at": row["last_seen_at"].isoformat() if row["last_seen_at"] else None,
            "created_at": row["created_at"].isoformat(),
            "active_vehicle_id": str(row["active_vehicle_id"]) if row["active_vehicle_id"] else None,
        }
        for row in rows
    ]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceRegistration,
    request: Request,
    response: Response,
    organization_id: UUID,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    require_csrf(request, context)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    _authorize(db, context, organization_id, "platform.tracking.manage")
    encryption_key = _require_encryption_key(db)

    source_id = db.execute(text("""
        INSERT INTO geo.data_sources (
            id, organization_id, provider, source_name, source_version,
            license_identifier, license_name, attribution_text, source_srid,
            collected_at, verification_status, responsible_actor_type,
            responsible_actor_id, publication_eligible
        ) VALUES (
            :id, :organization_id, 'MaaleNex MITP',
            'Internal vehicle telemetry (runtime)', 'a3.3',
            'INTERNAL_OPERATIONAL_DATA',
            'Internal operational data; no third-party map license asserted',
            'MaaleNex internal vehicle telemetry; source records retained; not approved for public publication',
            4326, :collected_at, 'unverified', 'system', 'runtime:mitp', false
        )
        ON CONFLICT (organization_id, provider, source_name)
        WHERE provider = 'MaaleNex MITP'
          AND source_name = 'Internal vehicle telemetry (runtime)'
        DO NOTHING
        RETURNING id
    """), {
        "id": uuid4(),
        "organization_id": organization_id,
        "collected_at": datetime.now(UTC),
    }).scalar_one_or_none()
    if source_id is None:
        existing_source = db.execute(text("""
            SELECT id, publication_eligible FROM geo.data_sources
            WHERE organization_id = :organization_id
              AND provider = 'MaaleNex MITP'
              AND source_name = 'Internal vehicle telemetry (runtime)'
            LIMIT 1
        """), {"organization_id": organization_id}).mappings().first()
        if existing_source is None or existing_source["publication_eligible"]:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="The internal MITP telemetry source is unavailable or not publication-restricted.",
            )
        source_id = existing_source["id"]

    device_id = uuid4()
    raw_credential = secrets.token_urlsafe(48)
    try:
        db.execute(text("""
            INSERT INTO geo.devices (
                id, organization_id, device_identifier, credential_ciphertext,
                credential_version, status, last_sequence, created_by, created_at
            ) VALUES (
                :id, :organization_id, :device_identifier, :credential_ciphertext,
                1, 'pending', 0, :created_by, :created_at
            )
        """), {
            "id": device_id,
            "organization_id": organization_id,
            "device_identifier": payload.device_identifier,
            "credential_ciphertext": encrypt_credential(raw_credential, encryption_key),
            "created_by": context.user.id,
            "created_at": datetime.now(UTC),
        })
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Device identifier already exists.")

    _audit(
        db, context, organization_id, "mitp.device.registered", device_id, "register",
        {"source_id": str(source_id), "credential_display_policy": "shown_once"},
    )
    db.commit()
    return {
        "id": str(device_id),
        "device_identifier": payload.device_identifier,
        "status": "pending",
        "credential": raw_credential,
        "credential_display_policy": "shown_once",
    }


@router.post("/devices/{device_id}/assignments", status_code=status.HTTP_201_CREATED)
def assign_device(
    device_id: UUID,
    payload: AssignmentRequest,
    request: Request,
    organization_id: UUID,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    require_csrf(request, context)
    _require_geo_permission(db, context, organization_id, "platform.tracking.manage")
    vehicle = db.execute(text("""
        SELECT id, status, review_status
        FROM public.vehicles
        WHERE id = :vehicle_id AND organization_id = :organization_id
        FOR UPDATE
    """), {
        "vehicle_id": payload.vehicle_id,
        "organization_id": organization_id,
    }).mappings().first()
    if vehicle is None or vehicle["status"] != "active" or vehicle["review_status"] != "approved":
        db.rollback()
        raise HTTPException(status_code=409, detail="Vehicle must be approved and active.")

    _authorize(db, context, organization_id, "platform.tracking.manage")
    device = db.execute(text("""
        SELECT id, status
        FROM geo.devices
        WHERE id = :device_id AND organization_id = :organization_id
        FOR UPDATE
    """), {"device_id": device_id, "organization_id": organization_id}).mappings().first()
    if device is None or device["status"] not in {"pending", "active"}:
        db.rollback()
        raise HTTPException(status_code=404, detail="Assignable device not found.")

    active = db.execute(text("""
        SELECT id FROM geo.device_vehicle_assignments
        WHERE organization_id = :organization_id
          AND device_id = :device_id
          AND unassigned_at IS NULL
        LIMIT 1
    """), {"organization_id": organization_id, "device_id": device_id}).scalar_one_or_none()
    if active is not None:
        db.rollback()
        raise HTTPException(status_code=409, detail="Device already has an active vehicle assignment.")

    assignment_id = uuid4()
    try:
        db.execute(text("""
            INSERT INTO geo.device_vehicle_assignments (
                id, organization_id, device_id, vehicle_id, assigned_by, assigned_at
            ) VALUES (
                :id, :organization_id, :device_id, :vehicle_id, :assigned_by, :assigned_at
            )
        """), {
            "id": assignment_id,
            "organization_id": organization_id,
            "device_id": device_id,
            "vehicle_id": payload.vehicle_id,
            "assigned_by": context.user.id,
            "assigned_at": datetime.now(UTC),
        })
        db.execute(text("""
            UPDATE geo.devices SET status = 'active'
            WHERE id = :device_id AND organization_id = :organization_id
        """), {"device_id": device_id, "organization_id": organization_id})
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vehicle or device already has an active assignment.")

    _audit(
        db, context, organization_id, "mitp.device.assigned", device_id, "assign",
        {"vehicle_id": str(payload.vehicle_id)},
    )
    db.commit()
    return {
        "assignment_id": str(assignment_id),
        "device_id": str(device_id),
        "vehicle_id": str(payload.vehicle_id),
        "status": "active",
    }


@router.post("/devices/{device_id}/assignments/end")
def end_device_assignment(
    device_id: UUID,
    request: Request,
    organization_id: UUID,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    require_csrf(request, context)
    _authorize(db, context, organization_id, "platform.tracking.manage")
    device = db.execute(text("""
        SELECT id, status FROM geo.devices
        WHERE id = :device_id AND organization_id = :organization_id
        FOR UPDATE
    """), {"device_id": device_id, "organization_id": organization_id}).mappings().first()
    if device is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Device not found.")
    assignment = db.execute(text("""
        SELECT id, vehicle_id FROM geo.device_vehicle_assignments
        WHERE organization_id = :organization_id
          AND device_id = :device_id
          AND unassigned_at IS NULL
        FOR UPDATE
    """), {"organization_id": organization_id, "device_id": device_id}).mappings().first()
    if assignment is None:
        db.rollback()
        raise HTTPException(status_code=409, detail="Device has no active vehicle assignment.")

    now = datetime.now(UTC)
    db.execute(text("""
        UPDATE geo.device_vehicle_assignments
        SET unassigned_at = :unassigned_at, unassigned_by = :unassigned_by
        WHERE id = :assignment_id AND organization_id = :organization_id
    """), {
        "unassigned_at": now,
        "unassigned_by": context.user.id,
        "assignment_id": assignment["id"],
        "organization_id": organization_id,
    })
    next_status = "pending" if device["status"] == "active" else device["status"]
    db.execute(text("""
        UPDATE geo.devices SET status = :status
        WHERE id = :device_id AND organization_id = :organization_id
    """), {"status": next_status, "device_id": device_id, "organization_id": organization_id})
    _audit(
        db, context, organization_id, "mitp.device.unassigned", device_id, "unassign",
        {"vehicle_id": str(assignment["vehicle_id"])},
    )
    db.commit()
    return {
        "device_id": str(device_id),
        "vehicle_id": str(assignment["vehicle_id"]),
        "status": next_status,
        "assignment_status": "ended",
    }


@router.post("/devices/{device_id}/credentials/rotate")
def rotate_device_credential(
    device_id: UUID,
    request: Request,
    response: Response,
    organization_id: UUID,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    require_csrf(request, context)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    _authorize(db, context, organization_id, "platform.tracking.manage")
    encryption_key = _require_encryption_key(db)
    device = db.execute(text("""
        SELECT id, status, credential_version
        FROM geo.devices
        WHERE id = :device_id AND organization_id = :organization_id
        FOR UPDATE
    """), {"device_id": device_id, "organization_id": organization_id}).mappings().first()
    if device is None or device["status"] == "revoked":
        db.rollback()
        raise HTTPException(status_code=404, detail="Rotatable device not found.")

    raw_credential = secrets.token_urlsafe(48)
    next_version = device["credential_version"] + 1
    db.execute(text("""
        UPDATE geo.devices
        SET credential_ciphertext = :credential_ciphertext,
            credential_version = :credential_version
        WHERE id = :device_id AND organization_id = :organization_id
    """), {
        "credential_ciphertext": encrypt_credential(raw_credential, encryption_key),
        "credential_version": next_version,
        "device_id": device_id,
        "organization_id": organization_id,
    })
    _audit(
        db, context, organization_id, "mitp.device.credential_rotated", device_id, "rotate",
        {"credential_version": next_version, "credential_display_policy": "shown_once"},
    )
    db.commit()
    return {
        "device_id": str(device_id),
        "credential": raw_credential,
        "credential_version": next_version,
        "credential_display_policy": "shown_once",
    }


@router.post("/devices/{device_id}/status")
def change_device_status(
    device_id: UUID,
    payload: DeviceStatusRequest,
    request: Request,
    organization_id: UUID,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    require_csrf(request, context)
    _authorize(db, context, organization_id, "platform.tracking.manage")
    device = db.execute(text("""
        SELECT id, status FROM geo.devices
        WHERE id = :device_id AND organization_id = :organization_id
        FOR UPDATE
    """), {"device_id": device_id, "organization_id": organization_id}).mappings().first()
    if device is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Device not found.")
    if device["status"] == "revoked":
        db.rollback()
        raise HTTPException(status_code=409, detail="Revoked devices cannot be reactivated.")

    if payload.status == "revoked":
        now = datetime.now(UTC)
        db.execute(text("""
            UPDATE geo.device_vehicle_assignments
            SET unassigned_at = :unassigned_at, unassigned_by = :unassigned_by
            WHERE organization_id = :organization_id
              AND device_id = :device_id
              AND unassigned_at IS NULL
        """), {
            "unassigned_at": now,
            "unassigned_by": context.user.id,
            "organization_id": organization_id,
            "device_id": device_id,
        })
    db.execute(text("""
        UPDATE geo.devices SET status = :status
        WHERE id = :device_id AND organization_id = :organization_id
    """), {
        "status": payload.status,
        "device_id": device_id,
        "organization_id": organization_id,
    })
    _audit(
        db, context, organization_id, f"mitp.device.{payload.status}",
        device_id, payload.status,
    )
    db.commit()
    return {"device_id": str(device_id), "status": payload.status}


@router.post("/telemetry", status_code=status.HTTP_202_ACCEPTED)
async def receive_telemetry(request: Request, response: Response, db: DatabaseSession) -> dict:
    response.headers["Cache-Control"] = "no-store"
    device_identifier = request.headers.get("X-MITP-Device-ID", "")
    request_timestamp = request.headers.get("X-MITP-Timestamp", "")
    signature = request.headers.get("X-MITP-Signature", "")
    if not device_identifier or not request_timestamp or not signature:
        raise HTTPException(status_code=401, detail="Device authentication headers are required.")

    client_host = request.client.host if request.client else ""
    loopback_hosts = {"127.0.0.1", "localhost", "::1", "testclient"}
    if request.url.scheme != "https" and client_host not in loopback_hosts and not settings.secure_cookies:
        raise HTTPException(status_code=400, detail="HTTPS is required for non-loopback telemetry clients.")

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > 4096:
        raise HTTPException(status_code=413, detail="Telemetry payload exceeds 4096 bytes.")
    body = await request.body()
    if len(body) > 4096:
        raise HTTPException(status_code=413, detail="Telemetry payload exceeds 4096 bytes.")

    try:
        payload = TelemetryPayload.model_validate_json(body)
        accepted = ingest_telemetry(
            db,
            device_identifier=device_identifier,
            request_timestamp=request_timestamp,
            request_body=body,
            signature=signature,
            payload=payload,
        )
        db.commit()
    except TelemetryRejected as exc:
        db.rollback()
        status_code = (
            503 if exc.reason in {
                "device_security_not_configured",
                "device_credential_unavailable",
                "telemetry_source_unavailable",
            } else 429 if exc.reason == "device_rate_limit_exceeded" else
            401 if exc.reason in {"device_not_active", "invalid_device_signature"} else 409
        )
        raise HTTPException(status_code=status_code, detail=exc.reason)
    except ValidationError:
        db.rollback()
        raise HTTPException(status_code=422, detail="Invalid telemetry payload.")
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Tenant-scoped telemetry storage is unavailable.")

    response = {
        "accepted": True,
        "telemetry_id": str(accepted["id"]),
        "sequence": accepted["sequence"],
    }
    return response


@router.get("/vehicles/{vehicle_id}/latest")
def read_latest_vehicle_position(
    vehicle_id: UUID,
    organization_id: UUID,
    response: Response,
    context: StaffContextDep,
    db: DatabaseSession,
) -> dict:
    _authorize(db, context, organization_id, "platform.tracking.read")
    row = db.execute(text("""
        SELECT vp.vehicle_id, ST_X(vp.geom)::double precision AS longitude,
               ST_Y(vp.geom)::double precision AS latitude, vp.recorded_at,
               vp.received_at, vp.speed_kph, vp.heading_degrees,
               vp.accuracy_meters, vp.is_synthetic
        FROM geo.vehicle_positions AS vp
        WHERE vp.organization_id = :organization_id
          AND vp.vehicle_id = :vehicle_id
        ORDER BY vp.recorded_at DESC, vp.received_at DESC, vp.id DESC
        LIMIT 1
    """), {"organization_id": organization_id, "vehicle_id": vehicle_id}).mappings().first()
    if row is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="No accepted telemetry is available.")
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Vary"] = "Cookie"
    db.commit()
    return {
        "vehicle_id": str(row["vehicle_id"]),
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "speed_kph": float(row["speed_kph"]),
        "heading_degrees": float(row["heading_degrees"]),
        "accuracy_meters": float(row["accuracy_meters"]),
        "recorded_at": row["recorded_at"].isoformat(),
        "received_at": row["received_at"].isoformat(),
        "source": "synthetic_gps_simulator" if row["is_synthetic"] else "unverified_device_data",
        "synthetic": row["is_synthetic"],
    }
