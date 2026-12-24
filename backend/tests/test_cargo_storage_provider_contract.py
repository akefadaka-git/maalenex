"""Synthetic provider-contract tests for C3's existing S3-compatible adapter."""
from __future__ import annotations

from botocore.exceptions import ClientError

from app.domains.fleet import object_storage


class ContractS3:
    def __init__(self, *, versioning=None, delete_response=None, delete_error=None, head_error=None):
        self.versioning = versioning or {}
        self.delete_response = delete_response or {"ResponseMetadata": {"RequestId": "req-synthetic"}}
        self.delete_error = delete_error
        self.head_error = head_error
        self.deleted = []
        self.headed = []

    def get_bucket_versioning(self, *, Bucket):
        return self.versioning

    def delete_object(self, *, Bucket, Key):
        self.deleted.append((Bucket, Key))
        if self.delete_error:
            raise self.delete_error
        return self.delete_response

    def head_object(self, *, Bucket, Key):
        self.headed.append((Bucket, Key))
        if self.head_error:
            raise self.head_error
        return {"ContentLength": 10}


def _target():
    return object_storage.CargoDeleteTarget(
        object_key="cargo-delivery/carrier-a/dispatch-a/object-1",
        bucket="synthetic-private",
        region="us-east-1",
        provider="s3_compatible_unversioned",
        endpoint_fingerprint=object_storage.sha256(
            b"https://storage.example.test"
        ).hexdigest(),
        versioning_status="Disabled",
    )


def _configure(monkeypatch, client):
    monkeypatch.setattr(object_storage, "_client", lambda: client)
    for name, value in {
        "object_storage_enabled": True,
        "object_storage_provider": "s3_compatible",
        "object_storage_endpoint": "https://storage.example.test",
        "object_storage_bucket": "synthetic-private",
        "object_storage_region": "us-east-1",
    }.items():
        monkeypatch.setattr(object_storage.settings, name, value)


def _client_error(code, status):
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}},
        "SyntheticOperation",
    )


def test_prepare_delete_target_accepts_only_unversioned_bucket(monkeypatch):
    client = ContractS3()
    _configure(monkeypatch, client)
    target = object_storage.prepare_cargo_delivery_delete_target(
        object_key="cargo-delivery/carrier-a/dispatch-a/object-1",
        carrier_organization_id="carrier-a",
        dispatch_id="dispatch-a",
    )
    assert target.versioning_status == "Disabled"
    assert target.provider == "s3_compatible_unversioned"


def test_prepare_delete_target_refuses_enabled_or_suspended_versioning(monkeypatch):
    for status in ("Enabled", "Suspended"):
        client = ContractS3(versioning={"Status": status})
        _configure(monkeypatch, client)
        try:
            object_storage.prepare_cargo_delivery_delete_target(
                object_key="cargo-delivery/carrier-a/dispatch-a/object-1",
                carrier_organization_id="carrier-a",
                dispatch_id="dispatch-a",
            )
        except object_storage.StorageNotConfigured:
            pass
        else:
            raise AssertionError(f"{status} versioning must be refused")


def test_prepare_delete_target_fails_closed_when_versioning_cannot_be_read(monkeypatch):
    from botocore.exceptions import ReadTimeoutError

    class UnavailableVersioning(ContractS3):
        def get_bucket_versioning(self, *, Bucket):
            raise ReadTimeoutError(endpoint_url="https://storage.example.test")

    _configure(monkeypatch, UnavailableVersioning())
    try:
        object_storage.prepare_cargo_delivery_delete_target(
            object_key="cargo-delivery/carrier-a/dispatch-a/object-1",
            carrier_organization_id="carrier-a",
            dispatch_id="dispatch-a",
        )
    except object_storage.StorageOperationFailed:
        pass
    else:
        raise AssertionError("Unknown versioning state must prevent deletion")


def test_execute_delete_rechecks_versioning_and_does_not_delete_if_changed(monkeypatch):
    client = ContractS3(versioning={"Status": "Enabled"})
    _configure(monkeypatch, client)
    try:
        object_storage.execute_cargo_delivery_delete(target=_target(), operation_key="op-123")
    except object_storage.StorageNotConfigured:
        pass
    else:
        raise AssertionError("Versioning change must prevent provider DELETE")
    assert client.deleted == []


def test_execute_delete_maps_success_and_provider_request_id(monkeypatch):
    client = ContractS3(delete_response={
        "ResponseMetadata": {"RequestId": "req-123"},
        "VersionId": "unexpected-version-id",
    })
    _configure(monkeypatch, client)
    result = object_storage.execute_cargo_delivery_delete(target=_target(), operation_key="op-123")
    assert result.outcome == "deleted"
    assert result.request_id == "req-123"
    assert result.version_id == "unexpected-version-id"
    assert client.deleted == [("synthetic-private", _target().object_key)]


def test_execute_delete_maps_transport_timeout_to_unknown_without_retry(monkeypatch):
    from botocore.exceptions import ReadTimeoutError

    client = ContractS3(delete_error=ReadTimeoutError(endpoint_url="https://storage.example.test"))
    _configure(monkeypatch, client)
    result = object_storage.execute_cargo_delivery_delete(target=_target(), operation_key="op-123")
    assert result.outcome == "unknown"
    assert result.error_code == "storage_response_unknown"
    assert len(client.deleted) == 1


def test_reconcile_treats_exact_key_404_as_deleted(monkeypatch):
    client = ContractS3(head_error=_client_error("NoSuchKey", 404))
    _configure(monkeypatch, client)
    result = object_storage.reconcile_cargo_delivery_delete(target=_target(), operation_key="op-123")
    assert result.outcome == "deleted"
    assert client.headed == [("synthetic-private", _target().object_key)]


def test_reconcile_treats_bucket_and_ambiguous_404_as_unknown(monkeypatch):
    # A 404 is not sufficient: only NoSuchKey proves absence of this exact object.
    errors = (
        _client_error("NoSuchBucket", 404),
        _client_error("404", 404),
        _client_error("NotFound", 404),
        ClientError(
            {"Error": {"Message": "resource not found"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            "SyntheticOperation",
        ),
    )
    for error in errors:
        client = ContractS3(head_error=error)
        _configure(monkeypatch, client)
        result = object_storage.reconcile_cargo_delivery_delete(
            target=_target(), operation_key="op-123",
        )
        assert result.outcome == "unknown"
        assert client.headed == [("synthetic-private", _target().object_key)]
        assert client.deleted == []


def test_reconcile_treats_present_exact_key_as_not_deleted(monkeypatch):
    client = ContractS3()
    _configure(monkeypatch, client)
    result = object_storage.reconcile_cargo_delivery_delete(target=_target(), operation_key="op-123")
    assert result.outcome == "not_deleted"
    assert client.headed == [("synthetic-private", _target().object_key)]


def test_reconcile_treats_forbidden_or_unknown_head_as_unknown(monkeypatch):
    for error in (_client_error("AccessDenied", 403), _client_error("InternalError", 500)):
        client = ContractS3(head_error=error)
        _configure(monkeypatch, client)
        result = object_storage.reconcile_cargo_delivery_delete(
            target=_target(), operation_key="op-123",
        )
        assert result.outcome == "unknown"
        assert result.error_code in {"AccessDenied", "InternalError"}


def test_delete_contract_rejects_missing_or_oversized_operation_key(monkeypatch):
    client = ContractS3()
    _configure(monkeypatch, client)
    for operation_key in ("", "x" * 161):
        try:
            object_storage.execute_cargo_delivery_delete(
                target=_target(), operation_key=operation_key,
            )
        except object_storage.InvalidStoredObject:
            pass
        else:
            raise AssertionError("Invalid operation key must be rejected")
    assert client.deleted == []
