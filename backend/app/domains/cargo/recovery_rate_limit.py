"""Atomic PostgreSQL fixed-window rate limiting for the authenticated C3 read API."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

DEFAULT_RECOVERY_API_LIMIT = 60
DEFAULT_RECOVERY_API_WINDOW_SECONDS = 60

_UPSERT_RATE_LIMIT = text(
    """
    INSERT INTO api_rate_limit_buckets
        (scope_key, window_started_at, request_count, updated_at)
    VALUES (:scope_key, :now, 1, :now)
    ON CONFLICT (scope_key) DO UPDATE
    SET
        window_started_at = CASE
            WHEN api_rate_limit_buckets.window_started_at <= :cutoff
            THEN EXCLUDED.window_started_at
            ELSE api_rate_limit_buckets.window_started_at
        END,
        request_count = CASE
            WHEN api_rate_limit_buckets.window_started_at <= :cutoff
            THEN 1
            ELSE api_rate_limit_buckets.request_count + 1
        END,
        updated_at = EXCLUDED.updated_at
    RETURNING request_count, window_started_at
    """
)


def enforce_recovery_rate_limit(
    db: Session,
    *,
    user_id: UUID,
    organization_id: UUID,
    endpoint: str,
    limit: int = DEFAULT_RECOVERY_API_LIMIT,
    window_seconds: int = DEFAULT_RECOVERY_API_WINDOW_SECONDS,
    now: datetime | None = None,
) -> None:
    """Atomically count authorized API reads; fail closed when the limit is exceeded."""
    if not endpoint or not 1 <= limit <= 600 or not 1 <= window_seconds <= 3600:
        raise ValueError("Invalid recovery API rate-limit configuration.")
    observed = now or datetime.now(UTC)
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=UTC)
    observed = observed.astimezone(UTC)
    scope_key = sha256(
        f"{user_id}:{organization_id}:{endpoint}".encode("utf-8")
    ).hexdigest()
    cutoff = observed - timedelta(seconds=window_seconds)
    count, window_started_at = db.execute(
        _UPSERT_RATE_LIMIT,
        {"scope_key": scope_key, "now": observed, "cutoff": cutoff},
    ).one()
    db.commit()

    if window_started_at.tzinfo is None:
        window_started_at = window_started_at.replace(tzinfo=UTC)
    retry_after = max(
        1,
        int((
            window_started_at + timedelta(seconds=window_seconds) - observed
        ).total_seconds()),
    )
    if int(count) > limit:
        raise HTTPException(
            status_code=429,
            detail="Recovery observability request rate limit exceeded.",
            headers={"Retry-After": str(retry_after)},
        )
