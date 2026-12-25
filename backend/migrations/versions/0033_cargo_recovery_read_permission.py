"""Register the explicit tenant-scoped C3 recovery read permission.

Revision ID: 0033_cargo_recovery_read_permission
Revises: 0032_cargo_class_status
"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0033_cargo_recovery_read_permission"
down_revision = "0032_cargo_class_status"
branch_labels = None
depends_on = None

PERMISSION_CODE = "cargo.recovery.read"


def upgrade() -> None:
    bind = op.get_bind()
    existing = bind.execute(
        sa.text("SELECT id FROM access_permissions WHERE code = :code"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
    if existing is None:
        bind.execute(
            sa.text(
                "INSERT INTO access_permissions (id, code, description) "
                "VALUES (:id, :code, :description)"
            ),
            {
                "id": uuid4(),
                "code": PERMISSION_CODE,
                "description": "Read tenant-scoped C3 cargo recovery observability.",
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    permission_id = bind.execute(
        sa.text("SELECT id FROM access_permissions WHERE code = :code"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
    if permission_id is None:
        return
    assigned = bind.execute(
        sa.text("SELECT COUNT(*) FROM access_role_permissions WHERE permission_id = :id"),
        {"id": permission_id},
    ).scalar_one()
    if assigned:
        raise RuntimeError(
            "Refusing to remove cargo.recovery.read while role grants still reference it."
        )
    bind.execute(sa.text("DELETE FROM access_permissions WHERE id = :id"), {"id": permission_id})
