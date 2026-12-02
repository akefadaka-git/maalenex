"""Privacy-bounded public-geography context builder for IROKA.

Only verified, licensed, published public map evidence may cross this boundary.
Coordinates, private tracking, tenant records and synthetic map fixtures are
intentionally excluded. The resulting request is advisory, never executable.
"""
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.integrations.iroka import IrokaAuthorizationRequest


class PublishedGeoEvidence(BaseModel):
    """One provenance-verified public map artifact eligible for AI context."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_ref: str = Field(min_length=3, max_length=96, pattern=r"^[A-Za-z0-9._:-]+$")
    dataset_id: str = Field(min_length=3, max_length=96, pattern=r"^[A-Za-z0-9._:-]+$")
    license_id: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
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
            raise ValueError("geographic evidence timestamps must be timezone-aware")
        return value.astimezone(UTC)


GeoIntent = Literal[
    "ROUTE_DISCOVERY",
    "ACCESSIBILITY",
    "PLACE_SUMMARY",
    "PUBLIC_TRANSPORT_CONTEXT",
]


def build_iroka_geo_request(
    *,
    request_id: UUID,
    correlation_id: UUID,
    actor_subject: str,
    policy_version: str,
    intent: GeoIntent,
    locale: Literal["am", "en"],
    evidence: tuple[PublishedGeoEvidence, ...],
    as_of: datetime,
) -> IrokaAuthorizationRequest:
    """Build a public-only, evidence-bound IROKA request from server-verified inputs.

    actor_subject must come from MaaleNex authentication, never request JSON.
    No free-form passenger query, coordinate, private position or tenant record
    is accepted by this builder.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    instant = as_of.astimezone(UTC)
    if not 1 <= len(evidence) <= 16:
        raise ValueError("between 1 and 16 published geography evidence items are required")

    refs = [item.evidence_ref for item in evidence]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate geography evidence references are not allowed")

    for item in evidence:
        if item.published_at > instant or item.verified_at > instant:
            raise ValueError("geography evidence cannot be published or verified in the future")
        if item.expires_at <= instant:
            raise ValueError("expired geography evidence cannot be sent to IROKA")

    datasets = sorted({item.dataset_id for item in evidence})
    licenses = sorted({item.license_id for item in evidence})
    geometries = sorted({item.geometry_type for item in evidence})

    return IrokaAuthorizationRequest(
        request_id=request_id,
        correlation_id=correlation_id,
        tenant_id=None,
        actor_subject=actor_subject,
        capability="geo.intelligence.recommend",
        resource="geography:public",
        policy_version=policy_version,
        requested_at=instant,
        data_classification="INTERNAL",
        context={
            "geo_scope": "public_published",
            "geo_evidence_classification": "PUBLIC",
            "intent": intent,
            "locale": locale,
            "evidence_refs": ",".join(refs),
            "dataset_ids": ",".join(datasets),
            "license_ids": ",".join(licenses),
            "geometry_types": ",".join(geometries),
            "evidence_count": len(evidence),
            "as_of": instant.isoformat(),
            "private_tracking_included": False,
            "synthetic_data_included": False,
        },
    )
