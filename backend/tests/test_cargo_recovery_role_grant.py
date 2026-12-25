"""PostgreSQL acceptance for the dedicated recovery auditor role."""
import os

import pytest
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.domains.identity.models import Permission, Role, RoleAssignment, RolePermission


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Requires the isolated PostgreSQL CI service.",
)
def test_recovery_auditor_role_has_only_read_permission_and_no_default_assignments():
    with SessionLocal() as db:
        role = db.scalar(
            select(Role).where(Role.code == "organization_cargo_auditor")
        )
        permission = db.scalar(
            select(Permission).where(Permission.code == "cargo.recovery.read")
        )
        assert role is not None
        assert permission is not None

        granted_codes = db.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role.id)
        ).all()
        assert granted_codes == ["cargo.recovery.read"]

        assignment_count = db.scalar(
            select(func.count()).select_from(RoleAssignment).where(
                RoleAssignment.role_id == role.id
            )
        )
        assert assignment_count == 0

        other_role_grants = db.scalars(
            select(Role.code)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                Permission.code == "cargo.recovery.read",
                Role.code != "organization_cargo_auditor",
            )
        ).all()
        assert other_role_grants == []
