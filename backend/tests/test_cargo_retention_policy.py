from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.domains.cargo.retention_policy import (
    RetentionBasis,
    RetentionClass,
    RetentionObligation,
    add_calendar_months,
    evaluate_retention_obligations,
)


UTC = timezone.utc


def obligation(
    retention_class: RetentionClass,
    *,
    basis: RetentionBasis = RetentionBasis.LEGAL,
    trigger_at: datetime | None = None,
    months: int | None = None,
    evidence_id=None,
    obligation_id=None,
) -> RetentionObligation:
    trigger = trigger_at or datetime(2020, 1, 31, tzinfo=UTC)
    return RetentionObligation.create(
        evidence_id=evidence_id or EVIDENCE_ID,
        classification_version="classification-v1",
        retention_class=retention_class,
        basis=basis,
        classified_at=datetime(2024, 1, 1, tzinfo=UTC),
        source_reference=f"source:{retention_class.value}",
        source_at=datetime(2020, 1, 15, tzinfo=UTC),
        trigger_type="verified_contract_close",
        trigger_at=trigger,
        legal_basis_reference=f"basis:{retention_class.value}",
        retention_months=months,
        obligation_id=obligation_id,
    )


EVIDENCE_ID = uuid4()


def test_calendar_month_arithmetic_clamps_month_end_and_leap_years():
    assert add_calendar_months(
        datetime(2024, 2, 29, 9, tzinfo=UTC), 12
    ) == datetime(2025, 2, 28, 9, tzinfo=UTC)
    assert add_calendar_months(
        datetime(2020, 2, 29, 9, tzinfo=UTC), 120
    ) == datetime(2030, 2, 28, 9, tzinfo=UTC)


def test_default_obligations_are_independent_ten_year_and_twenty_four_month_rows():
    accounting = obligation(RetentionClass.ACCOUNTING_RECORD)
    correspondence = obligation(RetentionClass.COMMERCIAL_CORRESPONDENCE)
    operational = obligation(
        RetentionClass.OPERATIONAL_EVIDENCE, basis=RetentionBasis.OPERATIONAL
    )

    assert accounting.retention_months == 120
    assert correspondence.retention_months == 120
    assert operational.retention_months == 24
    assert len({accounting.obligation_id, correspondence.obligation_id, operational.obligation_id}) == 3
    assert {accounting.source_reference, correspondence.source_reference, operational.source_reference} == {
        "source:accounting_record",
        "source:commercial_correspondence",
        "source:operational_evidence",
    }


def test_latest_mandatory_deadline_wins_when_legal_obligations_overlap():
    accounting = obligation(
        RetentionClass.ACCOUNTING_RECORD,
        trigger_at=datetime(2020, 1, 1, tzinfo=UTC),
    )
    correspondence = obligation(
        RetentionClass.COMMERCIAL_CORRESPONDENCE,
        trigger_at=datetime(2022, 6, 1, tzinfo=UTC),
    )
    operational = obligation(
        RetentionClass.OPERATIONAL_EVIDENCE,
        basis=RetentionBasis.OPERATIONAL,
        trigger_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    result = evaluate_retention_obligations([accounting, correspondence, operational])

    assert result.mandatory_deadline == datetime(2032, 6, 1, tzinfo=UTC)
    assert result.selected_deadline == datetime(2032, 6, 1, tzinfo=UTC)
    assert result.applicable_classes == (
        "accounting_record",
        "commercial_correspondence",
        "operational_evidence",
    )
    assert result.blocked is False


def test_later_operational_policy_deadline_can_extend_selected_deadline_not_legal_deadline():
    legal = obligation(
        RetentionClass.ACCOUNTING_RECORD,
        trigger_at=datetime(2020, 1, 1, tzinfo=UTC),
    )
    operational = obligation(
        RetentionClass.OPERATIONAL_EVIDENCE,
        basis=RetentionBasis.OPERATIONAL,
        trigger_at=datetime(2035, 1, 1, tzinfo=UTC),
        months=36,
    )

    result = evaluate_retention_obligations([legal, operational])

    assert result.mandatory_deadline == datetime(2030, 1, 1, tzinfo=UTC)
    assert result.selected_deadline == datetime(2038, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "field, value",
    [
        ("classified_at", datetime(2024, 1, 1)),
        ("source_at", datetime(2024, 1, 1)),
        ("trigger_at", datetime(2024, 1, 1)),
    ],
)
def test_obligation_rejects_naive_classification_source_or_trigger_dates(field, value):
    args = {
        "evidence_id": EVIDENCE_ID,
        "classification_version": "v1",
        "retention_class": RetentionClass.ACCOUNTING_RECORD,
        "basis": RetentionBasis.LEGAL,
        "classified_at": datetime(2024, 1, 1, tzinfo=UTC),
        "source_reference": "source:1",
        "source_at": datetime(2024, 1, 1, tzinfo=UTC),
        "trigger_type": "contract_close",
        "trigger_at": datetime(2024, 1, 1, tzinfo=UTC),
        "legal_basis_reference": "law:1",
    }
    args[field] = value
    with pytest.raises(ValueError, match="timezone-aware"):
        RetentionObligation.create(**args)


def test_obligation_rejects_missing_legal_or_source_provenance():
    args = {
        "evidence_id": EVIDENCE_ID,
        "classification_version": "v1",
        "retention_class": RetentionClass.ACCOUNTING_RECORD,
        "basis": RetentionBasis.LEGAL,
        "classified_at": datetime(2024, 1, 1, tzinfo=UTC),
        "source_reference": "",
        "source_at": datetime(2024, 1, 1, tzinfo=UTC),
        "trigger_type": "contract_close",
        "trigger_at": datetime(2024, 1, 1, tzinfo=UTC),
        "legal_basis_reference": "law:1",
    }
    with pytest.raises(ValueError, match="source_reference"):
        RetentionObligation.create(**args)
    args["source_reference"] = "source:1"
    args["legal_basis_reference"] = " "
    with pytest.raises(ValueError, match="legal_basis_reference"):
        RetentionObligation.create(**args)


def test_evaluation_rejects_mixed_evidence_and_duplicate_obligation_ids():
    first = obligation(RetentionClass.ACCOUNTING_RECORD)
    second_evidence = obligation(
        RetentionClass.COMMERCIAL_CORRESPONDENCE, evidence_id=uuid4()
    )
    with pytest.raises(ValueError, match="same evidence"):
        evaluate_retention_obligations([first, second_evidence])

    duplicate = obligation(
        RetentionClass.COMMERCIAL_CORRESPONDENCE,
        obligation_id=first.obligation_id,
    )
    with pytest.raises(ValueError, match="unique"):
        evaluate_retention_obligations([first, duplicate])


def test_evaluation_requires_at_least_one_obligation():
    with pytest.raises(ValueError, match="at least one"):
        evaluate_retention_obligations([])
