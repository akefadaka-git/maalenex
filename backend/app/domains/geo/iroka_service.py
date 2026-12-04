"""Compose canonical public GIS evidence into a minimized IROKA request.

This is an in-process, read-only adapter. It does not call IROKA or execute
business actions; the external gateway remains disabled until its trust profile
is independently verified.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.geo.iroka_evidence import read_public_iroka_evidence
from app.integrations.iroka import IrokaAuthorizationRequest
from app.integrations.iroka_geo import GeoIntent, PublishedGeoEvidence, build_iroka_geo_request


class GeoEvidenceUnavailableError(RuntimeError):
    """Raised when no current, eligible public evidence is available."""


def build_public_geo_iroka_request(
    db: Session,
    *,
    request_id: UUID,
    correlation_id: UUID,
    actor_subject: str,
    policy_version: str,
    intent: GeoIntent,
    locale: Literal["am", "en"],
    as_of: datetime,
    limit: int = 16,
) -> IrokaAuthorizationRequest:
    """Build a strict IROKA request using only the canonical public evidence view."""
    records = read_public_iroka_evidence(db, as_of=as_of, limit=limit)
    if not records:
        raise GeoEvidenceUnavailableError(
            "no current, reviewed, non-synthetic public geography evidence is available"
        )
    evidence = tuple(
        PublishedGeoEvidence.model_validate(record.model_dump()) for record in records
    )
    return build_iroka_geo_request(
        request_id=request_id,
        correlation_id=correlation_id,
        actor_subject=actor_subject,
        policy_version=policy_version,
        intent=intent,
        locale=locale,
        evidence=evidence,
        as_of=as_of,
    )
