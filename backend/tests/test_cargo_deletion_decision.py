from dataclasses import replace

import pytest

from app.domains.cargo.deletion_decision import (
    DELETION_DECISION_VERSION,
    DeletionFacts,
    evaluate_deletion,
)


@pytest.fixture
def eligible_facts():
    return DeletionFacts(
        deletion_enabled=True,
        evidence_exists=True,
        already_deleted=False,
        retention_obligations_resolved=True,
        rights_requests_clear=True,
        legal_holds_clear=True,
        dpo_suspensions_clear=True,
        classification_complete=True,
        sensitive_review_complete=True,
        retention_policy_approved=True,
        retention_expired=True,
        copy_inventory_complete=True,
        secondary_copies_clear=True,
        primary_copy_available=True,
        request_executable=True,
        requester_id="requester",
        verifier_id="verifier",
        approver_id="approver",
    )


def test_complete_eligible_facts_allow_with_versioned_stable_reason(eligible_facts):
    first = evaluate_deletion(eligible_facts)
    second = evaluate_deletion(eligible_facts)
    assert first == second
    assert first.allowed is True
    assert first.decision_code == "deletion_allowed"
    assert first.reason_codes == ()
    assert first.policy_version == DELETION_DECISION_VERSION


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("deletion_enabled", False, "deletion_disabled"),
        ("evidence_exists", False, "evidence_missing"),
        ("already_deleted", True, "evidence_already_deleted"),
        ("retention_obligations_resolved", False, "retention_obligation_unresolved"),
        ("rights_requests_clear", False, "rights_request_open"),
        ("legal_holds_clear", False, "legal_hold_active"),
        ("dpo_suspensions_clear", False, "dpo_suspension_active"),
        ("classification_complete", False, "classification_incomplete"),
        ("sensitive_review_complete", False, "sensitive_review_incomplete"),
        ("retention_policy_approved", False, "retention_policy_unapproved"),
        ("retention_expired", False, "retention_not_expired"),
        ("copy_inventory_complete", False, "copy_inventory_incomplete"),
        ("secondary_copies_clear", False, "secondary_copy_present"),
        ("primary_copy_available", False, "primary_copy_unavailable"),
        ("request_executable", False, "request_state_invalid"),
        ("approver_id", "requester", "requester_approver_not_distinct"),
        ("approver_id", "verifier", "verifier_approver_not_distinct"),
        ("verifier_id", "requester", "requester_verifier_not_distinct"),
    ],
)
def test_each_blocker_denies_with_deterministic_reason(eligible_facts, field, value, reason):
    decision = evaluate_deletion(replace(eligible_facts, **{field: value}))
    assert decision.allowed is False
    assert decision.decision_code == reason
    assert decision.reason_codes[0] == reason


def test_combined_blockers_follow_canonical_precedence(eligible_facts):
    facts = replace(
        eligible_facts,
        rights_requests_clear=False,
        legal_holds_clear=False,
        dpo_suspensions_clear=False,
        classification_complete=False,
        retention_policy_approved=False,
        copy_inventory_complete=False,
    )
    decision = evaluate_deletion(facts)
    assert decision.reason_codes == (
        "rights_request_open",
        "legal_hold_active",
        "dpo_suspension_active",
        "classification_incomplete",
        "retention_policy_unapproved",
        "copy_inventory_incomplete",
    )
    assert decision.decision_code == "rights_request_open"


def test_missing_actor_identities_fail_closed(eligible_facts):
    facts = replace(eligible_facts, requester_id=None, verifier_id=None)
    decision = evaluate_deletion(facts)
    assert decision.allowed is False
    assert decision.reason_codes == (
        "requester_approver_not_distinct",
        "verifier_approver_not_distinct",
        "requester_verifier_not_distinct",
    )


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("rights_requests_clear", False, "rights_request_open"),
        ("legal_holds_clear", False, "legal_hold_active"),
        ("dpo_suspensions_clear", False, "dpo_suspension_active"),
        ("retention_obligations_resolved", False, "retention_obligation_unresolved"),
        ("retention_expired", False, "retention_not_expired"),
        ("copy_inventory_complete", False, "copy_inventory_incomplete"),
    ],
)
def test_final_boundary_re_evaluation_denies_newly_changed_facts(
    eligible_facts, field, value, reason,
):
    # First assessment is only a snapshot; it is not an execution capability.
    dry_run_decision = evaluate_deletion(eligible_facts)
    assert dry_run_decision.allowed is True

    # Simulate a new obligation/hold/request/classification/copy fact after dry-run.
    current_facts = replace(eligible_facts, **{field: value})
    final_decision = evaluate_deletion(current_facts)
    assert final_decision.allowed is False
    assert final_decision.decision_code == reason


def test_unknown_boolean_fact_fails_closed(eligible_facts):
    decision = evaluate_deletion(replace(eligible_facts, already_deleted=None))
    assert decision.allowed is False
    assert decision.decision_code == "decision_input_invalid"


def test_blank_actor_identity_fails_closed(eligible_facts):
    decision = evaluate_deletion(replace(eligible_facts, requester_id=""))
    assert decision.allowed is False
    assert decision.decision_code == "requester_approver_not_distinct"
