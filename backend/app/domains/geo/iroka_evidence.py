"""Read the canonical, sanitized public geography evidence view for IROKA.

This module never reads tenant tracking tables or raw geometry. PostgreSQL
filters source verification, license evidence, publication status, expiry,
and synthetic-data exclusion before rows reach the application.
"""
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session


class PublicIrokaEvidenceRecord(BaseModel):
    """Maps one row from geo_public.iroka_evidence to the IROKA evidence shape."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_ref: str = Field(min_length=3, max_length=96)
    dataset_id: str = Field(min_length=3, max_length=96)
    license_id: str = Field(min_length=2, max_length=64)
    geometry_type: Literal["POINT", "LINESTRING", "POLYGON"]
    publication_status: Literal["PUBLISHED"]
    provenance_status: Literal["VERIFIED"]
    classification: Literal["PUBLIC"]
    is_synthetic: Literal[False] = False
    published_at: datetime
    verified_at: datetime
    expires_at: datetime

    @field_validator("published_at", "verified_at", "expires_at")
    @classmethod
    def require_aware_utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("public geography evidence timestamps must be timezone-aware")
        return value.astimezone(UTC)


_READ_PUBLIC_IROKA_EVIDENCE = text("""
    SELECT evidence_ref, dataset_id, license_id, geometry_type,
           publication_status, provenance_status, classification,
           is_synthetic, published_at, verified_at, expires_at
    FROM geo_public.iroka_evidence
    WHERE expires_at > :as_of
    ORDER BY expires_at ASC, evidence_ref ASC
    LIMIT :limit
""")


def read_public_iroka_evidence(
    db: Session,
    *,
    as_of: datetime,
    limit: int = 16,
) -> tuple[PublicIrokaEvidenceRecord, ...]:
    """Read at most 16 current public evidence records using the public-reader view."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    if not 1 <= limit <= 16:
        raise ValueError("limit must be between 1 and 16")

    instant = as_of.astimezone(UTC)
    rows = db.execute(
        _READ_PUBLIC_IROKA_EVIDENCE,
        {"as_of": instant, "limit": limit},
    ).mappings().all()
    return tuple(PublicIrokaEvidenceRecord.model_validate(dict(row)) for row in rows)
