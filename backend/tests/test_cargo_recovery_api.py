"""O2 authenticated and tenant-scoped C3 recovery API tests."""
import hashlib
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.domains.cargo import deletion_audit_history, recovery_observability
from app.domains.cargo.recovery_rate_limit import enforce_recovery_rate_limit
from app.domains.identity import authorization
from app.domains.identity.models import Permission, Role, RoleAssignment, RolePermission, User
from app.domains.organizations.models import Organization, OrganizationMembership
from app.routers import auth as auth_routes
from app.routers import cargo_recovery_observability as routes


class _Result:
    def one(self):
        return (0, 0, None)

    def first(self):
        return None

    def all(self):
        return []

    def one_or_none(self):
        return None


class _RequestResult(_Result):
    def __init__(self, row):
        self.row = row

    def one_or_none(self):
        return self.row


class _RecordingDB:
    def __init__(self, request_row=None):
        self.request_row = request_row
        self.execute_calls = 0
        self.statements = []

    def scalar(self, statement):
        rendered = str(statement)
        self.statements.append(rendered)
        return None if "min(" in rendered.lower() else 0

    def execute(self, statement):
        self.statements.append(str(statement))
        self.execute_calls += 1
        if self.execute_calls == 1 and self.request_row is not None:
            return _RequestResult(self.request_row)
        return _Result()



class _RateLimitResult:
    def __init__(self, count, window_started_at):
        self.row = (count, window_started_at)

    def one(self):
        return self.row


class _RateLimitDB:
    def __init__(self, count, window_started_at):
        self.count = count
        self.window_started_at = window_started_at
        self.statement = ""
        self.params = {}
        self.committed = False

    def execute(self, statement, params):
        self.statement = str(statement)
        self.params = params
        return _RateLimitResult(self.count, self.window_started_at)

    def commit(self):
        self.committed = True


def test_recovery_snapshot_applies_organization_filter_to_every_query():
    db = _RecordingDB()
    result = recovery_observability.build_recovery_observability_snapshot(
        db, organization_id=uuid4(),
    )
    assert result["scope"] == "c3_recovery"
    assert db.statements
    assert all("carrier_organization_id" in statement for statement in db.statements)


def test_deletion_history_lookup_is_tenant_scoped_before_returning_request():
    db = _RecordingDB()
    with pytest.raises(LookupError, match="deletion request not found"):
        deletion_audit_history.build_deletion_audit_history(
            db, deletion_request_id=uuid4(), organization_id=uuid4(),
        )
    assert len(db.statements) == 1
    assert "carrier_organization_id" in db.statements[0]


def test_audit_event_queries_are_scoped_by_event_organization_id():
    organization_id, request_id, evidence_id = uuid4(), uuid4(), uuid4()
    db = _RecordingDB(
        request_row=SimpleNamespace(id=request_id, evidence_id=evidence_id),
    )
    result = deletion_audit_history.build_deletion_audit_history(
        db, deletion_request_id=request_id, organization_id=organization_id,
    )
    assert result["returned_event_count"] == 0
    event_queries = [statement for statement in db.statements if "audit_events" in statement]
    assert len(event_queries) == 2
    assert all("audit_events.organization_id" in statement for statement in event_queries)



def test_recovery_rate_limit_uses_atomic_hashed_user_org_endpoint_bucket():
    user_id, organization_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    db = _RateLimitDB(count=1, window_started_at=now)

    enforce_recovery_rate_limit(
        db, user_id=user_id, organization_id=organization_id,
        endpoint="snapshot", limit=2, now=now,
    )

    expected_key = hashlib.sha256(
        f"{user_id}:{organization_id}:snapshot".encode()
    ).hexdigest()
    assert "ON CONFLICT" in db.statement
    assert db.params["scope_key"] == expected_key
    assert str(user_id) not in db.params["scope_key"]
    assert str(organization_id) not in db.params["scope_key"]
    assert db.committed


def test_recovery_rate_limit_returns_429_with_retry_after_when_exceeded():
    user_id, organization_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    db = _RateLimitDB(count=3, window_started_at=now - timedelta(seconds=10))

    with pytest.raises(HTTPException) as exc:
        enforce_recovery_rate_limit(
            db, user_id=user_id, organization_id=organization_id,
            endpoint="history", limit=2, now=now,
        )

    assert exc.value.status_code == 429
    assert 1 <= int(exc.value.headers["Retry-After"]) <= 60
    assert db.committed


def test_snapshot_route_denies_without_explicit_organization_permission(monkeypatch):
    monkeypatch.setattr(routes, "has_organization_permission", lambda *_args, **_kwargs: False)
    context = SimpleNamespace(user=SimpleNamespace(id=uuid4()))
    with pytest.raises(HTTPException) as exc:
        routes.read_recovery_snapshot(
            organization_id=uuid4(), finding_limit=10, context=context, db=object(),
        )
    assert exc.value.status_code == 403


def test_snapshot_route_passes_organization_scope_to_o1_service(monkeypatch):
    organization_id = uuid4()
    context = SimpleNamespace(user=SimpleNamespace(id=uuid4()))
    captured = {}
    monkeypatch.setattr(routes, "has_organization_permission", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(routes, "enforce_recovery_rate_limit", lambda *_args, **_kwargs: None)

    def build(_db, **kwargs):
        captured.update(kwargs)
        return {"scope": "c3_recovery", "summary": {}}

    monkeypatch.setattr(routes, "build_recovery_observability_snapshot", build)
    result = routes.read_recovery_snapshot(
        organization_id=organization_id, finding_limit=25, context=context, db=object(),
    )
    assert result["scope"] == "c3_recovery"
    assert captured == {"finding_limit": 25, "organization_id": organization_id}


def test_history_route_passes_organization_scope_and_bounds_to_o1_service(monkeypatch):
    organization_id, request_id = uuid4(), uuid4()
    context = SimpleNamespace(user=SimpleNamespace(id=uuid4()))
    captured = {}
    monkeypatch.setattr(routes, "has_organization_permission", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(routes, "enforce_recovery_rate_limit", lambda *_args, **_kwargs: None)

    def build(_db, **kwargs):
        captured.update(kwargs)
        return {"scope": "c3_deletion_request_audit_history"}

    monkeypatch.setattr(routes, "build_deletion_audit_history", build)
    result = routes.read_deletion_audit_history(
        organization_id=organization_id, request_id=request_id,
        window_days=30, max_events=20, context=context, db=object(),
    )
    assert result["scope"] == "c3_deletion_request_audit_history"
    assert captured == {
        "deletion_request_id": request_id, "window_days": 30,
        "max_events": 20, "organization_id": organization_id,
    }


def test_readonly_staff_context_does_not_touch_session_activity(monkeypatch):
    observed = {}

    def resolve(_db, *, raw_token, touch_last_seen=True):
        observed.update(raw_token=raw_token, touch_last_seen=touch_last_seen)
        return object()

    monkeypatch.setattr(auth_routes, "resolve_staff_session", resolve)
    request = SimpleNamespace(cookies={auth_routes.SESSION_COOKIE: "synthetic-session"})
    result = auth_routes.current_staff_context_readonly(request, object())
    assert result is not None
    assert observed == {"raw_token": "synthetic-session", "touch_last_seen": False}



def test_history_route_returns_404_for_cross_tenant_or_missing_request(monkeypatch):
    organization_id, request_id = uuid4(), uuid4()
    context = SimpleNamespace(user=SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(routes, "has_organization_permission", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(routes, "enforce_recovery_rate_limit", lambda *_args, **_kwargs: None)

    def missing_request(*_args, **_kwargs):
        raise LookupError("deletion request not found")

    monkeypatch.setattr(routes, "build_deletion_audit_history", missing_request)
    with pytest.raises(HTTPException) as exc:
        routes.read_deletion_audit_history(
            organization_id=organization_id, request_id=request_id,
            window_days=30, max_events=20, context=context, db=object(),
        )
    assert exc.value.status_code == 404


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Requires the isolated PostgreSQL CI service.",
)
def test_postgres_recovery_rate_limit_is_atomic_and_resets_window():
    user_id, organization_id = uuid4(), uuid4()
    endpoint = "integration-test"
    scope_key = hashlib.sha256(
        f"{user_id}:{organization_id}:{endpoint}".encode()
    ).hexdigest()
    now = datetime.now(UTC)
    db = SessionLocal()
    try:
        enforce_recovery_rate_limit(
            db, user_id=user_id, organization_id=organization_id,
            endpoint=endpoint, limit=2, now=now,
        )
        enforce_recovery_rate_limit(
            db, user_id=user_id, organization_id=organization_id,
            endpoint=endpoint, limit=2, now=now + timedelta(seconds=10),
        )
        with pytest.raises(HTTPException) as exc:
            enforce_recovery_rate_limit(
                db, user_id=user_id, organization_id=organization_id,
                endpoint=endpoint, limit=2, now=now + timedelta(seconds=20),
            )
        assert exc.value.status_code == 429
        enforce_recovery_rate_limit(
            db, user_id=user_id, organization_id=organization_id,
            endpoint=endpoint, limit=2, now=now + timedelta(seconds=61),
        )
        count = db.execute(
            text("SELECT request_count FROM api_rate_limit_buckets WHERE scope_key = :key"),
            {"key": scope_key},
        ).scalar_one()
        assert count == 1
    finally:
        db.execute(
            text("DELETE FROM api_rate_limit_buckets WHERE scope_key = :key"),
            {"key": scope_key},
        )
        db.commit()
        db.close()


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Requires the isolated PostgreSQL CI service.",
)
def test_organization_permission_requires_active_user_membership_organization_and_grant():
    # Keep synthetic authorization fixtures inside a rollback-on-close session;
    # committing them leaks a test-only role grant into later migration tests.
    with SessionLocal() as db:
        suffix = uuid4().hex
        user = User(
            login_identifier=f"recovery-reader-{suffix}@maalenex.invalid",
            display_name="Synthetic recovery reader", status="active",
        )
        organization = Organization(
            organization_type="operator",
            display_name=f"Synthetic recovery tenant {suffix}", status="approved",
        )
        role = Role(code=f"recovery.reader.{suffix}", description="Synthetic recovery reader")
        permission = db.scalar(select(Permission).where(
            Permission.code == routes.RECOVERY_READ_PERMISSION,
        ))
        assert permission is not None
        db.add_all([user, organization, role])
        db.flush()
        membership = OrganizationMembership(
            organization_id=organization.id, user_id=user.id, membership_status="active",
        )
        assignment = RoleAssignment(
            user_id=user.id, role_id=role.id, organization_id=organization.id,
        )
        db.add_all([membership, assignment])
        db.flush()
        db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        db.flush()
        assert authorization.has_organization_permission(
            db, user_id=user.id, organization_id=organization.id,
            permission_code=routes.RECOVERY_READ_PERMISSION,
        )
        membership.revoked_at = datetime.now(UTC)
        db.flush()
        assert not authorization.has_organization_permission(
            db, user_id=user.id, organization_id=organization.id,
            permission_code=routes.RECOVERY_READ_PERMISSION,
        )
        membership.revoked_at = None
        assignment.revoked_at = datetime.now(UTC)
        db.flush()
        assert not authorization.has_organization_permission(
            db, user_id=user.id, organization_id=organization.id,
            permission_code=routes.RECOVERY_READ_PERMISSION,
        )
        assignment.revoked_at = None
        organization.status = "suspended"
        db.flush()
        assert not authorization.has_organization_permission(
            db, user_id=user.id, organization_id=organization.id,
            permission_code=routes.RECOVERY_READ_PERMISSION,
        )
        organization.status = "approved"
        user.status = "suspended"
        db.flush()
        assert not authorization.has_organization_permission(
            db, user_id=user.id, organization_id=organization.id,
            permission_code=routes.RECOVERY_READ_PERMISSION,
        )
