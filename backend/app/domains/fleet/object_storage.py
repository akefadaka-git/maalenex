"""Private S3-compatible object storage for synthetic fleet-compliance fixtures."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from urllib.parse import urlparse

from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

ALLOWED_CONTENT_TYPES = {
    "application/pdf": b"%PDF-",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PRESIGN_TTL_SECONDS = 300


class StorageNotConfigured(RuntimeError):
    """Raised when object storage has not been explicitly configured."""


class InvalidStoredObject(ValueError):
    """Raised when an uploaded object is missing or fails validation."""


class StorageOperationFailed(RuntimeError):
    """Raised for retryable private object-storage failures."""


def _client() -> Any:
    if not settings.object_storage_enabled:
        raise StorageNotConfigured("Object storage is disabled.")
    if settings.object_storage_provider != "s3_compatible":
        raise StorageNotConfigured("Only the generic S3-compatible adapter is supported.")
    if not all((
        settings.object_storage_endpoint,
        settings.object_storage_bucket,
        settings.object_storage_access_key,
        settings.object_storage_secret_key,
    )):
        raise StorageNotConfigured("S3-compatible runtime configuration is incomplete.")

    parsed = urlparse(settings.object_storage_endpoint)
    host = (parsed.hostname or "").lower()
    local_endpoint = host in {"localhost", "127.0.0.1", "::1"}
    if not (local_endpoint and parsed.scheme == "http") and not (parsed.scheme == "https" and host):
        raise StorageNotConfigured("Endpoint must be a local test service or an HTTPS S3-compatible endpoint.")

    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint,
        region_name=settings.object_storage_region,
        aws_access_key_id=settings.object_storage_access_key,
        aws_secret_access_key=settings.object_storage_secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def create_compliance_upload_intent(
    *, organization_id: str, vehicle_id: str, content_type: str, content_length: int,
) -> dict[str, Any]:
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise InvalidStoredObject("Only PDF, JPEG and PNG evidence files are accepted.")
    if content_length < 1 or content_length > MAX_UPLOAD_BYTES:
        raise InvalidStoredObject("Evidence file must be between 1 byte and 10 MiB.")

    key = f"fleet-compliance/{organization_id}/{vehicle_id}/{uuid.uuid4().hex}"
    url = _client().generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.object_storage_bucket,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": content_length,
        },
        ExpiresIn=PRESIGN_TTL_SECONDS,
    )
    return {
        "object_key": key,
        "upload_url": url,
        "method": "PUT",
        "content_type": content_type,
        "max_bytes": MAX_UPLOAD_BYTES,
        "expires_in_seconds": PRESIGN_TTL_SECONDS,
    }


def verify_compliance_object(
    *, object_key: str, organization_id: str, vehicle_id: str,
) -> dict[str, Any]:
    expected_prefix = f"fleet-compliance/{organization_id}/{vehicle_id}/"
    if not object_key.startswith(expected_prefix) or ".." in object_key or object_key.endswith("/"):
        raise InvalidStoredObject("Evidence object key is not scoped to this vehicle and operator.")

    client = _client()
    try:
        head = client.head_object(Bucket=settings.object_storage_bucket, Key=object_key)
        length = int(head.get("ContentLength", 0))
        content_type = str(head.get("ContentType", "")).lower()
        if length < 1 or length > MAX_UPLOAD_BYTES:
            raise InvalidStoredObject("Stored evidence size is outside the permitted limit.")
        signature = ALLOWED_CONTENT_TYPES.get(content_type)
        if signature is None:
            raise InvalidStoredObject("Stored evidence media type is not permitted.")
        response = client.get_object(
            Bucket=settings.object_storage_bucket, Key=object_key, Range="bytes=0-15",
        )
        sample = response["Body"].read(16)
        if not sample.startswith(signature):
            raise InvalidStoredObject("Stored evidence file signature does not match its media type.")
    except InvalidStoredObject:
        raise
    except Exception as exc:
        raise InvalidStoredObject("Evidence object could not be verified in private storage.") from exc

    return {"content_type": content_type, "content_length": length}


def create_cargo_delivery_download_url(
    *, object_key: str, carrier_organization_id: str, dispatch_id: str,
    expires_in_seconds: int = 60,
) -> str:
    """Create a bounded private GET URL; callers must authorize before invoking."""
    if not 1 <= expires_in_seconds <= 300:
        raise ValueError("Private evidence download URL lifetime must be 1-300 seconds.")
    expected_prefix = f"cargo-delivery/{carrier_organization_id}/{dispatch_id}/"
    if not object_key.startswith(expected_prefix) or ".." in object_key or object_key.endswith("/"):
        raise InvalidStoredObject("Evidence object key is not scoped to this carrier dispatch.")
    try:
        return _client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.object_storage_bucket, "Key": object_key},
            ExpiresIn=expires_in_seconds,
        )
    except Exception as exc:
        raise StorageOperationFailed("Private evidence download authorization failed; retry is safe.") from exc


def delete_cargo_delivery_object(
    *, object_key: str, carrier_organization_id: str, dispatch_id: str,
) -> None:
    """Delete a private evidence object; storage errors are never reported as success."""
    expected_prefix = f"cargo-delivery/{carrier_organization_id}/{dispatch_id}/"
    if not object_key.startswith(expected_prefix) or ".." in object_key or object_key.endswith("/"):
        raise InvalidStoredObject("Evidence object key is not scoped to this carrier dispatch.")
    try:
        _client().delete_object(Bucket=settings.object_storage_bucket, Key=object_key)
    except Exception as exc:
        raise StorageOperationFailed("Private evidence deletion failed; retry is safe.") from exc


def create_cargo_delivery_upload_intent(
    *, carrier_organization_id: str, dispatch_id: str, content_type: str, content_length: int,
) -> dict[str, Any]:
    """Create a short-lived private upload URL scoped to one carrier dispatch."""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise InvalidStoredObject("Only PDF, JPEG and PNG evidence files are accepted.")
    if content_length < 1 or content_length > MAX_UPLOAD_BYTES:
        raise InvalidStoredObject("Evidence file must be between 1 byte and 10 MiB.")

    key = f"cargo-delivery/{carrier_organization_id}/{dispatch_id}/{uuid.uuid4().hex}"
    url = _client().generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.object_storage_bucket,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": content_length,
        },
        ExpiresIn=PRESIGN_TTL_SECONDS,
    )
    return {
        "object_key": key,
        "upload_url": url,
        "method": "PUT",
        "content_type": content_type,
        "max_bytes": MAX_UPLOAD_BYTES,
        "expires_in_seconds": PRESIGN_TTL_SECONDS,
    }


def verify_cargo_delivery_object(
    *, object_key: str, carrier_organization_id: str, dispatch_id: str,
) -> dict[str, Any]:
    """Verify a private delivery-evidence object belongs to the exact dispatch."""
    expected_prefix = f"cargo-delivery/{carrier_organization_id}/{dispatch_id}/"
    if not object_key.startswith(expected_prefix) or ".." in object_key or object_key.endswith("/"):
        raise InvalidStoredObject("Evidence object key is not scoped to this carrier dispatch.")

    client = _client()
    try:
        head = client.head_object(Bucket=settings.object_storage_bucket, Key=object_key)
        length = int(head.get("ContentLength", 0))
        content_type = str(head.get("ContentType", "")).lower()
        if length < 1 or length > MAX_UPLOAD_BYTES:
            raise InvalidStoredObject("Stored evidence size is outside the permitted limit.")
        signature = ALLOWED_CONTENT_TYPES.get(content_type)
        if signature is None:
            raise InvalidStoredObject("Stored evidence media type is not permitted.")
        response = client.get_object(
            Bucket=settings.object_storage_bucket, Key=object_key, Range="bytes=0-15",
        )
        try:
            sample = response["Body"].read(16)
        finally:
            response["Body"].close()
        if not sample.startswith(signature):
            raise InvalidStoredObject("Stored evidence file signature does not match its media type.")
    except InvalidStoredObject:
        raise
    except Exception as exc:
        error = getattr(exc, "response", {}).get("Error", {}).get("Code")
        if error in {"404", "NoSuchKey", "NotFound"}:
            raise InvalidStoredObject("Evidence object is missing from private storage.") from exc
        raise StorageOperationFailed("Private evidence storage verification failed; retry is safe.") from exc

    return {"content_type": content_type, "content_length": length}


@dataclass(frozen=True, slots=True)
class CargoDeleteTarget:
    """Validated immutable storage target snapshot; never contains credentials."""

    object_key: str
    bucket: str
    region: str
    provider: str
    endpoint_fingerprint: str
    versioning_status: str


@dataclass(frozen=True, slots=True)
class CargoDeleteOutcome:
    """Provider result. UNKNOWN must be reconciled, never blindly retried."""

    outcome: str
    request_id: str | None = None
    version_id: str | None = None
    error_code: str | None = None


def prepare_cargo_delivery_delete_target(
    *, object_key: str, carrier_organization_id: str, dispatch_id: str,
) -> CargoDeleteTarget:
    """Validate exact dispatch scope and refuse buckets with versioned delete semantics."""
    expected_prefix = f"cargo-delivery/{carrier_organization_id}/{dispatch_id}/"
    if not object_key.startswith(expected_prefix) or ".." in object_key or object_key.endswith("/"):
        raise InvalidStoredObject("Evidence object key is not scoped to this carrier dispatch.")
    client = _client()
    try:
        versioning = client.get_bucket_versioning(Bucket=settings.object_storage_bucket)
    except Exception as exc:
        raise StorageOperationFailed(
            "Bucket versioning state cannot be established; deletion was not attempted.",
        ) from exc
    status = str(versioning.get("Status") or "Disabled")
    if status in {"Enabled", "Suspended"}:
        raise StorageNotConfigured(
            "C3 deletion is disabled for versioned buckets until exact-version deletion is configured.",
        )
    endpoint = str(settings.object_storage_endpoint or "")
    return CargoDeleteTarget(
        object_key=object_key,
        bucket=str(settings.object_storage_bucket),
        region=str(settings.object_storage_region or ""),
        provider="s3_compatible_unversioned",
        endpoint_fingerprint=sha256(endpoint.encode("utf-8")).hexdigest(),
        versioning_status=status,
    )



def cargo_delete_target_matches_intent(
    *, target: CargoDeleteTarget, intent: Any, object_key: str, operation_key: str,
) -> bool:
    """Prove recovery retains the exact target and stable application operation identity."""
    return (
        target.object_key == object_key
        and intent.operation_key == operation_key
        and target.versioning_status == "Disabled"
        and target.provider == intent.provider
        and target.endpoint_fingerprint == intent.endpoint_fingerprint
        and target.bucket == intent.bucket
        and target.region == intent.region
        and sha256(object_key.encode("utf-8")).hexdigest() == intent.object_key_digest
    )


def _validated_cargo_delete_client(target: CargoDeleteTarget) -> Any:
    """Return one client bound to the original config after rechecking unversioned semantics."""
    endpoint = str(settings.object_storage_endpoint or "")
    if (
        not settings.object_storage_enabled
        or settings.object_storage_provider != "s3_compatible"
        or target.provider != "s3_compatible_unversioned"
        or target.endpoint_fingerprint != sha256(endpoint.encode("utf-8")).hexdigest()
        or target.bucket != str(settings.object_storage_bucket or "")
        or target.region != str(settings.object_storage_region or "")
    ):
        raise StorageNotConfigured(
            "Storage configuration no longer matches the immutable deletion target."
        )
    client = _client()
    try:
        versioning = client.get_bucket_versioning(Bucket=target.bucket)
    except (BotoCoreError, ClientError) as exc:
        raise StorageOperationFailed(
            "Bucket versioning state cannot be re-established; storage operation was not attempted."
        ) from exc
    current_status = str(versioning.get("Status") or "Disabled")
    if current_status != target.versioning_status or current_status in {"Enabled", "Suspended"}:
        raise StorageNotConfigured(
            "Bucket versioning changed after target preparation; storage operation was not attempted."
        )
    return client



def execute_cargo_delivery_delete(
    *, target: CargoDeleteTarget, operation_key: str,
) -> CargoDeleteOutcome:
    """Issue one delete request. A transport exception is UNKNOWN, not retryable failure."""
    if not operation_key or len(operation_key) > 160:
        raise InvalidStoredObject("A stable deletion operation key is required.")
    client = _validated_cargo_delete_client(target)
    try:
        response = client.delete_object(Bucket=target.bucket, Key=target.object_key)
    except (BotoCoreError, ClientError) as exc:
        response = getattr(exc, "response", None)
        error = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
        return CargoDeleteOutcome(
            outcome="unknown",
            error_code=str(error or "storage_response_unknown")[:80],
        )
    metadata = response.get("ResponseMetadata", {}) if isinstance(response, dict) else {}
    return CargoDeleteOutcome(
        outcome="deleted",
        request_id=str(metadata.get("RequestId")) if metadata.get("RequestId") else None,
        version_id=str(response.get("VersionId")) if response.get("VersionId") else None,
    )


def reconcile_cargo_delivery_delete(
    *, target: CargoDeleteTarget, operation_key: str,
) -> CargoDeleteOutcome:
    """Reconcile by checking the exact key; absence on an unversioned bucket is final."""
    if not operation_key or len(operation_key) > 160:
        raise InvalidStoredObject("A stable deletion operation key is required.")
    client = _validated_cargo_delete_client(target)
    try:
        client.head_object(Bucket=target.bucket, Key=target.object_key)
        return CargoDeleteOutcome(outcome="not_deleted")
    except (BotoCoreError, ClientError) as exc:
        response = getattr(exc, "response", None)
        error = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode") if isinstance(response, dict) else None
        # Only the provider's explicit exact-key absence code proves deletion.
        # HTTP 404 alone may describe a missing bucket or endpoint resource.
        if error == "NoSuchKey" and status == 404:
            return CargoDeleteOutcome(outcome="deleted")
        return CargoDeleteOutcome(
            outcome="unknown",
            error_code=str(error or "storage_reconciliation_unknown")[:80],
        )
