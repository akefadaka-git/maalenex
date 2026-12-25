"""Create the dedicated organization-scoped cargo recovery auditor role.

Revision ID: 0035_cargo_recovery_auditor_role
Revises: 0034_cargo_recovery_rate_limit
"""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0035_cargo_recovery_auditor_role"
down_revision = "0034_cargo_recovery_rate_limit"
branch_labels = None
depends_on = None

ROLE_CODE = "organization_cargo_auditor"
ROLE_DESCRIPTION = (
    "Read-only C3 cargo recovery observability within explicitly assigned organizations."
)
PERMISSION_CODE = "cargo.recovery.read"


def upgrade() -> None:
    bind = op.get_bind()
    permission_id = bind.execute(
        sa.text("SELECT id FROM access_permissions WHERE code = :code"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
    if permission_id is None:
        raise RuntimeError(
            "Required cargo.recovery.read permission is missing; apply revision 0033 first."
        )

    role_id = bind.execute(
        sa.text("SELECT id FROM access_roles WHERE code = :code"),
        {"code": ROLE_CODE},
    ).scalar_one_or_none()
    if role_id is None:
        role_id = uuid4()
        bind.execute(
            sa.text(
                "INSERT INTO access_roles (id, code, description) "
                "VALUES (:id, :code, :description)"
            ),
            {"id": role_id, "code": ROLE_CODE, "description": ROLE_DESCRIPTION},
        )

    # This is the only grant created by this revision. RoleAssignment remains
    # empty: an administrator must assign the role to a specific organization.
    # The API authorization dependency additionally requires active membership,
    # active staff status, and an approved organization for every request.
    existing = bind.execute(
        sa.text(
            "SELECT id FROM access_role_permissions "
            "WHERE role_id = :role_id AND permission_id = :permission_id"
        ),
        {"role_id": role_id, "permission_id": permission_id},
    ).scalar_one_or_none()
    if existing is None:
        bind.execute(
            sa.text(
                "INSERT INTO access_role_permissions (id, role_id, permission_id) "
                "VALUES (:id, :role_id, :permission_id)"
            ),
            {"id": uuid4(), "role_id": role_id, "permission_id": permission_id},
        )


def downgrade() -> None:
    bind = op.get_bind()
    role_id = bind.execute(
        sa.text("SELECT id FROM access_roles WHERE code = :code"),
        {"code": ROLE_CODE},
    ).scalar_one_or_none()
    if role_id is None:
        return

    assignments = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM access_role_assignments WHERE role_id = :role_id"
        ),
        {"role_id": role_id},
    ).scalar_one()
    if assignments:
        raise RuntimeError(
            "Refusing to remove organization_cargo_auditor while role assignments exist."
        )

    bind.execute(
        sa.text("DELETE FROM access_role_permissions WHERE role_id = :role_id"),
        {"role_id": role_id},
    )
    bind.execute(
        sa.text("DELETE FROM access_roles WHERE id = :role_id"),
        {"role_id": role_id},
    )
