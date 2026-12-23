"""Independent, auditable retention obligations for Cargo delivery evidence.

This module is deliberately persistence-agnostic. It defines the C1 policy
model without introducing a database table or changing an existing migration.
Each legal or operational basis is represented as its own immutable obligation.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4


class RetentionClass(StrEnum):
    ACCOUNTING_RECORD = "accounting_record"
    COMMERCIAL_CORRESPONDENCE = "commercial_correspondence"
    OPERATIONAL_EVIDENCE = "operational_evidence"


class RetentionBasis(StrEnum):
    LEGAL = "legal"
    OPERATIONAL = "operational"


DEFAULT_RETENTION_MONTHS: dict[RetentionClass, int] = {
    RetentionClass.ACCOUNTING_RECORD: 120,
    RetentionClass.COMMERCIAL_CORRESPONDENCE: 120,
    RetentionClass.OPERATIONAL_EVIDENCE: 24,
}


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")


def add_calendar_months(value: datetime, months: int) -> datetime:
    """Add calendar months, clamping month-end dates instead of using 30-day years."""
    _require_aware(value, "value")
    if months <= 0:
        raise ValueError("months must be a positive integer")
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    if year > 9999:
        raise ValueError("retention deadline exceeds the supported calendar")
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


@dataclass(frozen=True, slots=True)
class RetentionObligation:
    """One independently evidenced retention obligation for one evidence item."""

    obligation_id: UUID
    evidence_id: UUID
    classification_version: str
    retention_class: RetentionClass
    basis: RetentionBasis
    retention_months: int
    classified_at: datetime
    source_reference: str
    source_at: datetime
    trigger_type: str
    trigger_at: datetime
    legal_basis_reference: str
    deadline_at: datetime

    @classmethod
    def create(
        cls,
        *,
        evidence_id: UUID,
        classification_version: str,
        retention_class: RetentionClass,
        basis: RetentionBasis,
        classified_at: datetime,
        source_reference: str,
        source_at: datetime,
        trigger_type: str,
        trigger_at: datetime,
        legal_basis_reference: str,
        retention_months: int | None = None,
        obligation_id: UUID | None = None,
    ) -> "RetentionObligation":
        """Create one obligation from reviewed classification/source/trigger evidence."""
        if not classification_version.strip():
            raise ValueError("classification_version is required")
        if not source_reference.strip():
            raise ValueError("source_reference is required")
        if not trigger_type.strip():
            raise ValueError("trigger_type is required")
        if not legal_basis_reference.strip():
            raise ValueError("legal_basis_reference is required")
        for name, value in (
            ("classified_at", classified_at),
            ("source_at", source_at),
            ("trigger_at", trigger_at),
        ):
            _require_aware(value, name)
        months = (
            DEFAULT_RETENTION_MONTHS[retention_class]
            if retention_months is None
            else retention_months
        )
        if months <= 0:
            raise ValueError("retention_months must be positive")
        return cls(
            obligation_id=obligation_id or uuid4(),
            evidence_id=evidence_id,
            classification_version=classification_version,
            retention_class=retention_class,
            basis=basis,
            retention_months=months,
            classified_at=classified_at,
            source_reference=source_reference,
            source_at=source_at,
            trigger_type=trigger_type,
            trigger_at=trigger_at,
            legal_basis_reference=legal_basis_reference,
            deadline_at=add_calendar_months(trigger_at, months),
        )


@dataclass(frozen=True, slots=True)
class RetentionEvaluation:
    """Resolved deadlines across all independent obligations for one evidence item."""

    evidence_id: UUID
    obligations: tuple[RetentionObligation, ...]
    mandatory_deadline: datetime | None
    selected_deadline: datetime | None
    applicable_classes: tuple[str, ...]
    blocked: bool


def evaluate_retention_obligations(
    obligations: tuple[RetentionObligation, ...] | list[RetentionObligation],
) -> RetentionEvaluation:
    """Select the latest applicable deadline; never collapse independent legal bases."""
    rows = tuple(obligations)
    if not rows:
        raise ValueError("at least one complete retention obligation is required")
    evidence_ids = {row.evidence_id for row in rows}
    if len(evidence_ids) != 1:
        raise ValueError("all obligations must refer to the same evidence item")
    obligation_ids = [row.obligation_id for row in rows]
    if len(set(obligation_ids)) != len(obligation_ids):
        raise ValueError("obligation identifiers must be unique")

    legal_deadlines = [
        row.deadline_at for row in rows if row.basis is RetentionBasis.LEGAL
    ]
    all_deadlines = [row.deadline_at for row in rows]
    return RetentionEvaluation(
        evidence_id=rows[0].evidence_id,
        obligations=rows,
        mandatory_deadline=max(legal_deadlines) if legal_deadlines else None,
        selected_deadline=max(all_deadlines),
        applicable_classes=tuple(sorted({row.retention_class.value for row in rows})),
        blocked=False,
    )
