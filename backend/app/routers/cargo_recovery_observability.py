"""Authenticated, tenant-scoped read-only C3 recovery observability API."""
# ruff: noqa: B008
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.domains.cargo.deletion_audit_history import build_deletion_audit_history
from app.domains.cargo.recovery_observability import build_recovery_observability_snapshot
from app.domains.cargo.recovery_rate_limit import enforce_recovery_rate_limit
from app.domains.identity.authorization import has_organization_permission
from app.domains.identity.service import StaffContext
from app.routers.auth import current_staff_context_readonly

router = APIRouter(prefix="/cargo/recovery", tags=["cargo recovery observability"])
RECOVERY_READ_PERMISSION = "cargo.recovery.read"


def _require_recovery_read(
    db: Session, context: StaffContext, organization_id: UUID,
) -> None:
    if not has_organization_permission(
        db,
        user_id=context.user.id,
        organization_id=organization_id,
        permission_code=RECOVERY_READ_PERMISSION,
    ):
        raise HTTPException(
            status_code=403,
            detail="Organization-scoped cargo recovery read permission is required.",
        )


@router.get("/organizations/{organization_id}/snapshot")
def read_recovery_snapshot(
    organization_id: UUID,
    finding_limit: int = Query(default=100, ge=1, le=500),
    context: StaffContext = Depends(current_staff_context_readonly),
    db: Session = Depends(get_db),
) -> dict:
    _require_recovery_read(db, context, organization_id)
    enforce_recovery_rate_limit(
        db, user_id=context.user.id, organization_id=organization_id, endpoint="snapshot",
    )
    return build_recovery_observability_snapshot(
        db, finding_limit=finding_limit, organization_id=organization_id,
    )


@router.get("/organizations/{organization_id}/deletion-requests/{request_id}/history")
def read_deletion_audit_history(
    organization_id: UUID,
    request_id: UUID,
    window_days: int = Query(default=3650, ge=1, le=3650),
    max_events: int = Query(default=100, ge=1, le=200),
    context: StaffContext = Depends(current_staff_context_readonly),
    db: Session = Depends(get_db),
) -> dict:
    _require_recovery_read(db, context, organization_id)
    enforce_recovery_rate_limit(
        db, user_id=context.user.id, organization_id=organization_id, endpoint="history",
    )
    try:
        return build_deletion_audit_history(
            db, deletion_request_id=request_id, window_days=window_days,
            max_events=max_events, organization_id=organization_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Deletion request not found.") from exc
